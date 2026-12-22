"""GPU resources and drawing. Everything here can be rebuilt after a device loss."""

from importlib.resources import files

import numpy as np
import wgpu

from ..sim.world import WORLD_W
from .post import HDR, Post, begin_pass
from .shapes import INSTANCE, ShapeBatch
from .sparks import CAPACITY, PARTICLE, Sparks
from .view import DAYLIGHT, MAX_LIGHTS, View

VIEW_HEIGHT = 1080.0  # world units visible vertically at any window size
BACKGROUND = (0.0025, 0.006, 0.016, 1.0)
OVER = {"src_factor": "one", "dst_factor": "one-minus-src-alpha", "operation": "add"}


def request_device() -> wgpu.GPUDevice:
    adapter = wgpu.gpu.request_adapter_sync(power_preference="high-performance")
    return adapter.request_device_sync(label="emberline")


class Renderer:
    """Draws the world in HDR, adds bloom, then draws the HUD sharply on top.

    Without `heights` the sea is left out and shapes are drawn on a plain background.
    """

    def __init__(
        self,
        device: wgpu.GPUDevice,
        target_format: str,
        heights: np.ndarray | None = None,
        capacity: int = 4096,
        bloom: float = 1.0,
    ):
        self.device = device
        self.capacity = capacity
        self.uniforms = np.zeros(8 + MAX_LIGHTS * 4, np.float32)
        usage = wgpu.BufferUsage
        self.uniform_buffer = device.create_buffer(
            size=self.uniforms.nbytes, usage=usage.UNIFORM | usage.COPY_DST
        )
        self.instance_buffer = device.create_buffer(
            size=capacity * INSTANCE.itemsize, usage=usage.STORAGE | usage.COPY_DST
        )
        self.particle_buffer = device.create_buffer(
            size=CAPACITY * PARTICLE.itemsize,
            usage=usage.STORAGE | usage.COPY_DST | usage.COPY_SRC,
        )
        self.sent_from: Sparks | None = None
        self.sent_total = 0

        self.post = Post(device, target_format, bloom)
        strip = "triangle-strip"
        self.shapes = self._layer("shapes", strip, HDR, self.instance_buffer, OVER)
        self.hud = self._layer("shapes", strip, target_format, self.instance_buffer, OVER)
        self.particles = self._layer("particles", strip, HDR, self.particle_buffer, OVER)
        self.sea = None
        if heights is not None:
            buffer = device.create_buffer_with_data(data=heights, usage=usage.STORAGE)
            self.sea = self._layer("sea", "triangle-list", HDR, buffer, None)

    def _layer(self, name: str, topology: str, target: str, storage, blend):
        """A pipeline and its bindings, for a shader that reads the frame and one buffer."""
        code = files("emberline").joinpath(f"shaders/{name}.wgsl").read_text()
        shader = self.device.create_shader_module(label=name, code=code)
        output = {"format": target}
        if blend:
            output["blend"] = {"color": blend, "alpha": blend}
        pipeline = self.device.create_render_pipeline(
            label=name,
            layout="auto",
            vertex={"module": shader, "entry_point": "vs"},
            primitive={"topology": topology},
            fragment={"module": shader, "entry_point": "fs", "targets": [output]},
        )
        group = self.device.create_bind_group(
            layout=pipeline.get_bind_group_layout(0),
            entries=[
                {"binding": 0, "resource": {"buffer": self.uniform_buffer}},
                {"binding": 1, "resource": {"buffer": storage}},
            ],
        )
        return pipeline, group

    def set_bloom(self, amount: float) -> None:
        self.post.set_bloom(amount)

    def check_device(self) -> None:
        """Raise GPUError if the device is lost.

        Call this before acquiring a window texture: on a lost device that call aborts the
        whole process inside wgpu-native, whereas a buffer write raises a normal exception.
        """
        self.device.queue.write_buffer(self.uniform_buffer, 0, self.uniforms)

    def _send_particles(self, sparks: Sparks) -> None:
        """Copy only the particles added since the last frame."""
        new = sparks.total - self.sent_total
        write = self.device.queue.write_buffer
        if sparks is not self.sent_from or new >= CAPACITY:
            write(self.particle_buffer, 0, sparks.data)
        elif new:
            start = self.sent_total % CAPACITY
            first = min(new, CAPACITY - start)
            offset = start * PARTICLE.itemsize
            write(self.particle_buffer, offset, sparks.data[start : start + first])
            if new > first:
                write(self.particle_buffer, 0, sparks.data[: new - first])
        self.sent_from, self.sent_total = sparks, sparks.total

    def draw(
        self,
        texture: wgpu.GPUTexture,
        batch: ShapeBatch,
        time: float,
        view: View = DAYLIGHT,
        sparks: Sparks | None = None,
    ) -> None:
        if batch.count > self.capacity:
            raise ValueError("shape batch is larger than the GPU buffer")
        width, height = texture.size[:2]
        self.post.resize((width, height))
        half_h = VIEW_HEIGHT / 2
        half_w = half_h * width / height
        scale = height / VIEW_HEIGHT
        self.uniforms[:7] = (view.camera, WORLD_W, half_w, half_h, scale, time, view.darkness)
        self.uniforms[8:] = view.lights.ravel()
        self.device.queue.write_buffer(self.uniform_buffer, 0, self.uniforms)
        if batch.count:
            self.device.queue.write_buffer(self.instance_buffer, 0, batch.active)
        if sparks:
            self._send_particles(sparks)

        def draw_layer(target, layer, *counts) -> None:
            target.set_pipeline(layer[0])
            target.set_bind_group(0, layer[1])
            target.draw(*counts)

        encoder = self.device.create_command_encoder()
        world = begin_pass(encoder, self.post.scene, clear=BACKGROUND)
        in_world = batch.count if batch.hud_start is None else batch.hud_start
        if self.sea:
            draw_layer(world, self.sea, 3)
        if in_world:
            draw_layer(world, self.shapes, 4, in_world)
        if sparks:
            draw_layer(world, self.particles, 4, CAPACITY)
        world.end()

        self.post.run_bloom(encoder)

        final = begin_pass(encoder, texture.create_view())
        self.post.draw_combined(final)
        if batch.count > in_world:
            draw_layer(final, self.hud, 4, batch.count - in_world, 0, in_world)
        final.end()
        self.device.queue.submit([encoder.finish()])
