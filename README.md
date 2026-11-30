# Ильфа

Смотрим визиты пациентов, сегменты и выручку. Для некоторых сегментов можно сделать черновик сообщения.

## Запуск

Если окружения ещё нет, создайте его:

```bash
uv venv .ilfa_env
```

Потом запустите:

```bash
uv pip install --python .ilfa_env/bin/python -r requirements.txt
.ilfa_env/bin/python -m streamlit run app.py
```

## Данные

```text
data/
  patients_segments.csv
  cleaned_data_bundle/
    patients.csv
    visits_clean.csv
    visit_lines_clean.csv
```
