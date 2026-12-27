"""블로그와 팟캐스트의 래스터 처리. 스크립트 실행 환경에서만 Skia를 사용한다."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import skia


def _color(rgb):
    return skia.Color(*rgb)


class CaptionFont:
    """같은 글꼴로 문구 길이를 계산하고 한글을 그린다."""

    def __init__(self, path, size):
        face = skia.Typeface.MakeFromFile(str(path))
        if face is None:
            raise OSError(f"글꼴을 열 수 없습니다. {path}")
        self.size = size
        self.font = skia.Font(face, size)
        self.font.setSubpixel(True)


class Raster:
    """컬러 이미지 하나를 소유한다. 합성은 원본 위에, 크기 변경은 새 객체에 적용한다."""

    def __init__(self, size, fill=(0, 0, 0, 0)):
        self.size = self.width, self.height = size
        self.surface = skia.Surface(self.width, self.height)
        self.canvas = self.surface.getCanvas()
        self.canvas.clear(_color(fill))

    @classmethod
    def _fromImage(cls, image):
        frame = cls((image.width(), image.height()))
        frame.canvas.drawImage(image, 0, 0)
        return frame

    @classmethod
    def open(cls, source):
        data = source if isinstance(source, bytes) else Path(source).read_bytes()
        # 픽셀 해독이 끝날 때까지 원본 버퍼의 참조를 유지한다.
        encoded = skia.Data.MakeWithCopy(data)
        try:
            codec = skia.Codec.MakeFromData(encoded)
        except RuntimeError as error:
            raise ValueError("이미지 형식을 확인할 수 없습니다.") from error
        if codec is None:
            raise ValueError("이미지 형식을 확인할 수 없습니다.")
        info = codec.getInfo()
        if info.width() * info.height() > 64_000_000:
            raise ValueError("이미지의 픽셀 수가 처리 범위를 초과했습니다.")
        pixels = np.empty((info.height(), info.width(), 4), dtype=np.uint8)
        rgba = skia.ImageInfo.Make(info.width(), info.height(), skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
        if codec.getPixels(rgba, pixels, pixels.strides[0]) != skia.Codec.kSuccess:
            raise ValueError("이미지 해독이 완료되지 않았습니다.")
        return cls._fromImage(skia.Image.fromarray(pixels, colorType=rgba.colorType(), alphaType=rgba.alphaType()))

    def snapshot(self):
        return self.surface.makeImageSnapshot()

    def save(self, path, fmt, *, quality):
        data = self.snapshot().encodeToData({"JPEG": skia.kJPEG, "WEBP": skia.kWEBP}[fmt], quality)
        if data is None:
            raise OSError(f"{fmt} 인코딩에 실패했습니다.")
        Path(path).write_bytes(bytes(data))

    def resize(self, size):
        sampling = skia.SamplingOptions(skia.CubicResampler.Mitchell())
        return Raster._fromImage(self.snapshot().resize(*size, sampling))

    def crop(self, bounds):
        return Raster._fromImage(self.snapshot().makeSubset(skia.IRect.MakeLTRB(*bounds)))

    def rgb(self):
        return self.snapshot().toarray(colorType=skia.kRGBA_8888_ColorType)[:, :, :3]

    def toned(self, grayscale, contrast, brightness):
        rgb = self.rgb().astype(np.float32)
        gray = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
        rgb += (gray[:, :, None] - rgb) * grayscale
        rgb *= contrast
        rgb += gray.mean() * (1 - contrast)
        rgb *= brightness
        frame = np.empty((self.height, self.width, 4), dtype=np.uint8)
        frame[:, :, :3] = np.clip(rgb, 0, 255)
        frame[:, :, 3] = 255
        return Raster._fromImage(skia.Image.fromarray(frame, colorType=skia.kRGBA_8888_ColorType))

    def blur(self, sigma):
        target = Raster(self.size)
        blur = skia.ImageFilters.Blur(sigma, sigma, skia.TileMode.kClamp)
        target.canvas.drawImage(self.snapshot(), 0, 0, skia.SamplingOptions(), skia.Paint(ImageFilter=blur))
        return target

    def paste(self, other, point=(0, 0), *, circle=False):
        x, y = point
        with skia.AutoCanvasRestore(self.canvas):
            if circle:
                clip = skia.Path()
                clip.addOval(skia.Rect.MakeXYWH(x, y, *other.size))
                self.canvas.clipPath(clip, True)
            self.canvas.drawImage(other.snapshot(), x, y)
        return self

    def textlength(self, value, *, font):
        return font.font.measureText(value)

    def text(self, point, value, *, font, fill, anchor=None):
        x, y = point
        metrics = font.font.getMetrics()
        baseline = y - (metrics.fAscent + metrics.fDescent) / 2 if anchor == "lm" else y - metrics.fAscent
        self.canvas.drawString(value, x, baseline, font.font, skia.Paint(Color=_color(fill), AntiAlias=True))

    def ellipse(self, bounds, *, fill):
        self.canvas.drawOval(skia.Rect.MakeLTRB(*bounds), skia.Paint(Color=_color(fill), AntiAlias=True))

    def line(self, points, *, fill):
        (x, y), (right, bottom) = points
        self.canvas.drawRect(skia.Rect.MakeLTRB(x, y, right + 1, bottom + 1), skia.Paint(Color=_color(fill)))

    def rectangle(self, points, *, fill):
        (x, y), (right, bottom) = points
        self.canvas.drawRect(skia.Rect.MakeLTRB(x, y, right, bottom), skia.Paint(Color=_color(fill)))
