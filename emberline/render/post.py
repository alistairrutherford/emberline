"""Off-screen HDR target, bloom, and the final copy to the window."""

from importlib.resources import files

import numpy as np
import wgpu

HDR = "rgba16float"
LEVELS = 5
BLOOM = 0.30  # amount at full strength


class Post:
    def __init__(self, device: wgpu.GPUDevice, target_format: str, bloom: float = 1.0):
        self.device = device
        code = files("emberline").joinpath("shaders/post.wgsl").read_text()
        self.shader = device.create_shader_module(label="post", code=code)
        self.sampler = device.create_sampler(mag_filter="linear", min_filter="linear")
        add = {"src_factor": "one", "dst_factor": "one", "operation": "add"}
        self.bright = self._pipeline("fs_bright", HDR)
        self.shrink = self._pipeline("fs_shrink", HDR)
        self.grow = self._pipeline("fs_grow", HDR, {"color": add, "alpha": add})
        self.combine = self._pipeline("fs_combine", target_format)
        self.amount = device.create_buffer(
            size=16, usage=wgpu.BufferUsage.UNIFORM | wgpu.BufferUsage.COPY_DST
        )
        self.set_bloom(bloom)
        self.size = (0, 0)

    def set_bloom(self, amount: float) -> None:
        data = np.array([amount * BLOOM, 0, 0, 0], np.float32)
        self.device.queue.write_buffer(self.amount, 0, data)

    def _pipeline(self, entry: str, target: str, blend=None):
        output = {"format": target}
        if blend:
            output["blend"] = blend
        return self.device.create_render_pipeline(
            label=entry,
            layout="auto",
            vertex={"module": self.shader, "entry_point": "vs"},
            primitive={"topology": "triangle-list"},
            fragment={"module": self.shader, "entry_point": entry, "targets": [output]},
        )

    def resize(self, size: tuple[int, int]) -> None:
        """Make textures and bindings to suit the window; does nothing if it has not changed."""
        if size == self.size:
            return
        self.size = size
        usage = wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.TEXTURE_BINDING

        def target(width: int, height: int):
            texture = self.device.create_texture(size=(width, height, 1), format=HDR, usage=usage)
            return texture.create_view()

        self.scene = target(*size)
        halves = [(max(size[0] >> i, 1), max(size[1] >> i, 1)) for i in range(1, LEVELS + 1)]
        self.levels = [target(*half) for half in halves]
        self.passes = [(self.bright, self._bind(self.bright, self.scene), self.levels[0], "clear")]
        for wide, narrow in zip(self.levels, self.levels[1:], strict=False):
            self.passes.append((self.shrink, self._bind(self.shrink, wide), narrow, "clear"))
        for i in range(LEVELS - 1, 0, -1):
            narrow, wide = self.levels[i], self.levels[i - 1]
            self.passes.append((self.grow, self._bind(self.grow, narrow), wide, "load"))
        self.combine_group = self._bind(self.combine, self.scene, self.levels[0])

    def _bind(self, pipeline, source, bloom=None):
        entries = [
            {"binding": 0, "resource": self.sampler},
            {"binding": 1, "resource": source},
        ]
        if bloom is not None:
            entries.append({"binding": 2, "resource": bloom})
            entries.append({"binding": 3, "resource": {"buffer": self.amount}})
        return self.device.create_bind_group(
            layout=pipeline.get_bind_group_layout(0), entries=entries
        )

    def run_bloom(self, encoder) -> None:
        for pipeline, group, view, load in self.passes:
            step = begin_pass(encoder, view, load)
            step.set_pipeline(pipeline)
            step.set_bind_group(0, group)
            step.draw(3)
            step.end()

    def draw_combined(self, render_pass) -> None:
        render_pass.set_pipeline(self.combine)
        render_pass.set_bind_group(0, self.combine_group)
        render_pass.draw(3)


def begin_pass(encoder, view, load: str = "clear", clear=(0.0, 0.0, 0.0, 1.0)):
    return encoder.begin_render_pass(
        color_attachments=[
            {"view": view, "clear_value": clear, "load_op": load, "store_op": "store"}
        ]
    )
