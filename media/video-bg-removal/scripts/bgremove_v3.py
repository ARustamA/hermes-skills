"""Версия 3: локальный цвет объекта строится из ОЧИЩЕННЫХ цветов (деление с
модельной альфой), а не из сырых пикселей. Две итерации проекции.

Проблема v2: seed-цвета брались из непрозрачных пикселей (a >= 0.98) как есть.
На тонких клиньях (острие плаща) таких пикселей рядом мало, inpaint подмешивал
розовый фон -> F_ref становился розовым -> проекция считалась ненадежной ->
оставалась модельная альфа -> розовая кайма.

v3: seed = деление I по модельной альфе (уже без примеси фона), порог seed
a >= 0.85, радиус inpaint меньше (3), + вторая итерация проекции.
"""
import cv2
import numpy as np

BG_MIN_CONTRAST = 30.0
SEED_MIN_ALPHA = 0.85
INPAINT_RADIUS = 3


def _unmix(I, alpha, B):
    a_safe = np.maximum(alpha, 1e-4)[..., None]
    Fr = (I - (1.0 - a_safe) * B) / a_safe
    in_gamut = np.all((Fr > -0.02) & (Fr < 1.02), axis=-1)
    return Fr, in_gamut


def _subject_bbox(alpha, pad=40):
    H, W = alpha.shape
    ys, xs = np.nonzero(alpha > 0.5)
    if len(ys) == 0:
        return 0, H, 0, W
    return (max(int(ys.min()) - pad, 0), min(int(ys.max()) + pad + 1, H),
            max(int(xs.min()) - pad, 0), min(int(xs.max()) + pad + 1, W))


def local_fg_color(I, alpha, B):
    """Локальный цвет объекта: seed - очищенные цвета, дальше inpaint."""
    H, W = alpha.shape
    Bc = B.astype(np.float32).reshape(1, 1, 3)
    F = np.broadcast_to(Bc, (H, W, 3)).copy()

    y0, y1, x0, x1 = _subject_bbox(alpha)
    Ic = I[y0:y1, x0:x1]
    ac = alpha[y0:y1, x0:x1]

    Fr, in_gamut = _unmix(Ic, ac, Bc)
    contrast = np.linalg.norm(Fr - Bc, axis=-1) * 255.0
    seeds = (ac >= SEED_MIN_ALPHA) & in_gamut & (contrast > BG_MIN_CONTRAST)
    if seeds.sum() < 50:
        seeds = ac >= 0.98
        if seeds.sum() < 50:
            return F

    holes = (~seeds).astype(np.uint8)
    F_crop = np.empty_like(Ic)
    for ch in range(3):
        plane = np.where(seeds, np.clip(Fr[..., ch], 0, 1) * 255, 0).astype(np.uint8)
        filled = cv2.inpaint(plane, holes, INPAINT_RADIUS, cv2.INPAINT_TELEA)
        F_crop[..., ch] = filled.astype(np.float32) / 255.0

    F[y0:y1, x0:x1] = F_crop
    # внутри твёрдого объекта seed-цвета = исходные (они уже чистые)
    solid = ac >= 0.98
    F[y0:y1, x0:x1][solid] = Ic[solid]
    return F


def fill_enclosed_holes(alpha, thr=0.5):
    """Заливает замкнутые дыры внутри силуэта.

    Модель иногда теряет часть объекта, когда та сливается с фоном по
    контрасту: на клипе 5-4.mp4 белые рукава в момент, когда персонаж сводит
    руки за спину, выпадали из маски как дыры (кадр 27: 3639 px замкнутых дыр,
    из них 3318 белых - ровно рукава).

    Замкнутая дыра ВНУТРИ силуэта не может быть фоном: фон не бывает окружён
    объектом. Значит, это часть объекта, и её надо вернуть. Дыры, где
    действительно видно фон (щель между пальцами), заливаются тоже, но их
    потом снимает цветовое правило "цвет == фон -> альфа 0": там пиксель
    совпадает с фоном.
    """
    if alpha.ndim == 3:                      # пачка кадров (N, H, W)
        out = alpha.copy()
        for i in range(alpha.shape[0]):
            out[i] = fill_enclosed_holes(alpha[i], thr)
        return out
    m = alpha > thr
    if not m.any():
        return alpha
    h, w = m.shape
    pad = np.zeros((h + 2, w + 2), np.uint8)
    pad[1:-1, 1:-1] = m.astype(np.uint8)
    inv = (1 - pad).astype(np.uint8)
    ff = np.zeros((inv.shape[0] + 2, inv.shape[1] + 2), np.uint8)
    tmp = inv.copy()
    cv2.floodFill(tmp, ff, (0, 0), 2, flags=4)
    holes = (tmp == 1)[1:-1, 1:-1]
    if not holes.any():
        return alpha
    out = alpha.copy()
    out[holes] = 1.0
    return out


def project_alpha(I, alpha, B, F_ref, bg_tolerance=10.0, protect=None, protect_thr=0.9):
    """Проекция на прямую B->F_ref + жёсткое правило "пиксель == фон -> прозрачный".

    Правило нужно для случаев, где локальный цвет ненадёжен (например, щель
    между пальцами: там и сам пиксель, и F_ref совпадают с фоном, проекция
    неприменима, но пиксель однозначно фон).

    protect - альфа модели. Там, где модель уверена (protect >= protect_thr),
    совпадение цвета с фоном НЕ доказывает, что это фон: предположение правила
    ("цвет == фон -> это фон") верно, только если ЦВЕТ ОБЪЕКТА отличается от
    фона. Когда объект того же цвета, что и фон (зелёное платье на зелёном
    фоне), правило выбивает дырки в объекте - см. test_bg_same_color_fg.py.
    """
    Bc = B.astype(np.float32).reshape(1, 1, 3)
    d = F_ref - Bc
    dd = np.sum(d * d, axis=-1)
    reliable = (np.linalg.norm(d, axis=-1) * 255.0) > BG_MIN_CONTRAST
    num = np.sum((I - Bc) * d, axis=-1)
    a_proj = np.where(reliable, num / np.maximum(dd, 1e-6), 1.0)
    a_proj = np.clip(a_proj, 0.0, 1.0).astype(np.float32)

    d_bg = np.linalg.norm(I - Bc, axis=-1) * 255.0
    erase = d_bg < bg_tolerance
    if protect is not None:
        erase &= protect < protect_thr
    a_proj = np.where(erase, 0.0, a_proj)
    return a_proj


def final_color(I, a_color, B, F_ref, a_out=None):
    """Цвет переднего плана.

    a_color - альфа, согласованная с цветом (из проекции). Именно по ней
               считается деление: если взять меньшую альфу (после shrink или
               сглаживания), деление усилит примесь фона и вернёт розовую кайму.
    a_out   - если задана, цвет берётся из F_ref там, где a_color ~ 0, но
               финальная альфа > 0 (например, temporal bleeding).
    """
    Bc = B.astype(np.float32).reshape(1, 1, 3)
    Fr, in_gamut = _unmix(I, a_color, Bc)
    use_div = (a_color > 0.04) & in_gamut
    F = np.where(use_div[..., None], np.clip(Fr, 0.0, 1.0), F_ref)
    if a_out is not None:
        # там, где по форме пиксель есть, а по цвету - чистый фон, берём
        # локальный цвет объекта, а не деление (иначе - кайма)
        only_out = (a_out > 0.05) & (a_color <= 0.04)
        F = np.where(only_out[..., None], F_ref, F)
        F = np.where((a_out <= 0.0)[..., None], Bc, F)
    else:
        F = np.where((a_color <= 0.0)[..., None], Bc, F)
    return (F * 255.0).clip(0, 255).astype(np.uint8)


def refine_frame(I, alpha_model, B, iters=2):
    """Полный цикл уточнения для одного кадра -> (F_uint8, alpha)."""
    Bc = B.astype(np.float32).reshape(1, 1, 3)
    alpha = alpha_model.copy()
    F_ref = None
    for _ in range(iters):
        F_ref = local_fg_color(I, alpha, B)
        a_proj = project_alpha(I, alpha, B, F_ref)
        alpha = np.minimum(alpha, a_proj)
    F = final_color(I, alpha, B, F_ref)
    return F, alpha
