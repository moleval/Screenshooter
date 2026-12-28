"""
Модуль: constants.py
Описание: Общие константы приложения.
          Содержит пороговые значения, размеры, отступы и Z-значения.
          Цвета вынесены в ThemeManager (модуль theme.py).
"""

import math

# ==============================================================
# Базовые константы (существующие)
# ==============================================================

HIT_AREA_PADDING = 8
MIN_RECT_SIZE = 5
MIN_ARROW_LENGTH = 8
MIN_SCALE = 0.1

# Верхняя граница коэффициента аннотаций нужна, чтобы размеры шрифта
# и пера не переполняли целочисленные API Qt. 20× достаточно для
# пресетов ×1/×2/×5/×10 и ручного ввода с запасом.
MAX_ANNOTATION_SCALE = 20.0
MAX_ANNOTATION_POINT_SIZE = 8000


def clamp_annotation_scale(value, default=1.0):
    """Возвращает положительный конечный масштаб в допустимых пределах."""
    try:
        scale = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(scale) or scale <= 0:
        return default
    return min(scale, MAX_ANNOTATION_SCALE)


def clamp_font_point_size(value, minimum=1):
    """Безопасно приводит размер шрифта к int в пределах Qt."""
    try:
        size = float(value)
    except (TypeError, ValueError):
        return minimum
    if not math.isfinite(size):
        return minimum
    size = min(max(size, float(minimum)), float(MAX_ANNOTATION_POINT_SIZE))
    return int(round(size))

# ==============================================================
# Перетаскивание за пределы подложки
# ==============================================================

# Масштаб мягкого торможения: чем дальше курсор за границей подложки,
# тем меньше фактическое перемещение объекта. Внутри подложки влияние 0.
DRAG_OUTSIDE_DAMPING = 160.0

# ==============================================================
# Режим обрезки — размеры
# ==============================================================

CROP_CURSOR_SIZE = 32
CROP_LABEL_MARGIN = 10
CROP_LABEL_PADDING = 6
CROP_LABEL_FONT_SIZE = 12
CROP_STATUS_FONT_SIZE = 14
CROP_CURSOR_OUTLINE_WIDTH = 3
CROP_CURSOR_LINE_WIDTH = 1

# ==============================================================
# Режим обрезки — Z-значения
# ==============================================================

CROP_OVERLAY_Z = 1000
CROP_RECT_Z = 1001
CROP_LABEL_Z = 1002