# hermes-skills

Набор скиллов для [Hermes Agent](https://github.com/NousResearch/hermes-agent) — порт
рабочих скиллов из моей конфигурации DeepSeek Harness на Ubuntu-сервер (Hermes VM101).

Формат совместим с Hermes: `skills/<категория>/<скилл>/SKILL.md` (+ `scripts/`, `references/`).

## Что внутри

| Скилл | Назначение |
| --- | --- |
| `productivity/i-have-adhd` | Формат ответов под ADHD: действие первым, шаги пронумерованы |
| `productivity/office` | Роутер офисных задач |
| `productivity/office-docx` | Word: создание, правка, проверка `.docx` |
| `productivity/office-xlsx` | Excel: книга, ячейки, формулы |
| `productivity/office-pptx` | PowerPoint: слайды, диаграммы |
| `productivity/office-export-pdf` | Экспорт офисного файла в PDF |
| `productivity/office-recalculate` | Пересчёт формул и проверка кэша значений |
| `productivity/office-render` | Рендер страниц в PNG и визуальная проверка |
| `software-development/ub-mode` | Дисциплина правки кода: work → right → practice |
| `software-development/karpathy-guidelines` | Простота, хирургичность, проверяемость |
| `research/understanding-anything` | Разбор темы через мыслительные фреймворки |
| `smart-home/yandex-station` | Управление рутованной Яндекс Станцией (SSH+ADB), мост диалогов |
| `media/video-bg-removal` | Снятие однотонного фона с видео с честной альфой |

## Установка в Hermes

```bash
hermes skills tap add ARustamA/hermes-skills     # добавить репозиторий как источник
hermes skills search hermes-skills               # найти скиллы
hermes skills install ARustamA/hermes-skills/skills/productivity/office-docx
```

Либо вручную:

```bash
git clone https://github.com/ARustamA/hermes-skills.git ~/.hermes/skills/hermes-skills
```

Скиллы активны сразу: они попадают в индекс как `/<имя-скилла>`.

## Требования на сервере

- Офисные скиллы: `apt-get install -y libreoffice-writer libreoffice-calc
  libreoffice-impress poppler-utils`, Python-окружение `~/.hermes/venvs/office`
  (`python-docx openpyxl python-pptx XlsxWriter Pillow lxml`).
- Видео-скилл: `ffmpeg` в PATH, Python-окружение `~/.hermes/venvs/video`
  (`numpy opencv-python-headless Pillow`), для матки — ComfyUI по HTTP
  (`COMFYUI_URL` + `BIREFNET_WORKFLOW`) либо локальный ComfyUI-core.

## Лицензия

MIT, см. [LICENSE](LICENSE).
