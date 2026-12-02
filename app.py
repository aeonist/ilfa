import os
from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import APIError, Groq

project_dir = Path(__file__).parent
st.set_page_config(page_title="Ильфа — демо", layout="wide")
st.html(project_dir / "styles.css")

load_dotenv(project_dir / ".env")
api_key = os.getenv("GROQ_API_KEY")
if not api_key:
    try:
        api_key = st.secrets.get("GROQ_API_KEY")
    except FileNotFoundError:
        api_key = None

data_dir = project_dir / "data"
if not (data_dir / "patients_segments.csv").exists():
    data_dir = project_dir / "demo_data"
demo = data_dir.name == "demo_data"
clean_dir = data_dir / "cleaned_data_bundle"

patients = pd.read_csv(clean_dir / "patients.csv")
visits = pd.read_csv(clean_dir / "visits_clean.csv", parse_dates=["visit_date"])
services = pd.read_csv(clean_dir / "visit_lines_clean.csv", parse_dates=["visit_date"])
segments = pd.read_csv(data_dir / "patients_segments.csv", sep=";")

patients = patients.merge(
    segments[["patient_id", "segment"]],
    on="patient_id",
    validate="one_to_one",
)

with st.container(key="app-nav", horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    st.html('<div class="ilfa-brand"><span aria-hidden="true"></span>Ильфа</div>', width="content")
    page = st.radio("Раздел", ["Пациенты", "Аналитика"], horizontal=True, label_visibility="collapsed", width="content")

if page == "Аналитика":
    st.title("Аналитика")
    if demo:
        st.caption("Учебные данные для демонстрации интерфейса.")

    revenue = patients["revenue_clinic"].sum()
    revenue_text = f"{revenue / 1_000_000:.2f}".replace(".", ",")

    with st.container(key="analysis-metrics", horizontal=True, gap="large"):
        st.metric("Пациентов" if demo else "Пациентов в архиве", len(patients), width="content")
        st.metric("Сегментов", patients["segment"].nunique(), width="content")
        st.metric("Выручка за 12 месяцев", f"{revenue_text} млн ₽", width="content")

    summary = patients.groupby("segment")["revenue_clinic"].agg(
        ["count", "sum", "median"]
    )
    summary.columns = ["Пациентов", "Выручка, ₽", "Медианный LTV, ₽"]
    months = visits["visit_date"].dt.strftime("%Y-%m")
    monthly_revenue = visits.groupby(months)["visit_revenue_clinic"].sum()
    service_rows = services[services["is_money_flow"] == 0]
    service_revenue = service_rows.groupby("service_name")["amount"].sum()
    top_services = service_revenue.nlargest(10).round(2)

    with st.container(key="analysis-layout"):
        trend_col, segments_col = st.columns([1.1, 1], gap="medium")
        with trend_col.container(border=True, key="trend"):
            st.subheader("Выручка по месяцам")
            st.line_chart(monthly_revenue.rename("Выручка"), x_label="Месяц", y_label="₽", color="#c9ef99", height=240)

        with segments_col.container(border=True, key="segment-table"):
            st.subheader("Сегменты")
            summary.index = summary.index.str.split(". ", n=1, regex=False).str[-1]
            summary.index.name = "Сегмент"
            st.dataframe(summary.round(2), height=240)

    with st.container(border=True, key="services-ranking"):
        st.subheader("Топ-10 услуг по выручке")
        st.dataframe(top_services.rename("Выручка, ₽").rename_axis("Услуга"))

    st.stop()

segment_options = sorted(patients["segment"].unique(), key=lambda label: label.split(".", 1)[0].zfill(2))
st.title("Пациенты")
if demo:
    st.caption(f"Демо на вымышленных данных · сегментов в базе — {len(segment_options)}")
preferred_segment = "6. Только гигиена" if demo else "5. Разовые, не вернулись"
default_segment = segment_options.index(preferred_segment) if preferred_segment in segment_options else 0
with st.container(key="patient-filters"):
    segment_col, patient_col = st.columns(2, gap="medium")
    segment = segment_col.selectbox(
        "Сегмент", segment_options, index=default_segment,
        format_func=lambda label: label.split(". ", 1)[-1],
    )

    segment_patients = patients[patients["segment"] == segment]
    segment_col.caption(f"Пациентов в сегменте — {len(segment_patients)}")
    patient_options = sorted(segment_patients["patient_id"])
    patient_id = patient_col.selectbox("Пациент", patient_options)
patient = segment_patients[segment_patients["patient_id"] == patient_id].iloc[0]

days = int(patient["days_since_last_visit"])
paid_visits = int(patient["paid_visits"])

patient_visits = visits[visits["patient_id"] == patient_id].sort_values("visit_date", ascending=False)
patient_services = services[services["patient_id"] == patient_id].sort_values("visit_date", ascending=False)

with st.container(key="patient-workspace"):
    history_col, message_col = st.columns([1.12, 1], gap="medium")

    with history_col.container(border=True, key="history-panel"):
        st.subheader("История пациента")
        with st.container(horizontal=True, gap="small"):
            st.metric("Последний визит", f"{days} дн. назад", width="content")
            st.metric("Оплаченных визитов", paid_visits, width="content")
        date_column = st.column_config.DateColumn("Дата", format="DD.MM.YYYY")
        st.markdown("**Услуги**")
        st.dataframe(
            patient_services[["visit_date", "service_name", "doctor"]],
            hide_index=True,
            column_config={"visit_date": date_column, "service_name": "Услуга", "doctor": "Врач"},
        )
        st.markdown("**Визиты**")
        st.dataframe(
            patient_visits[["visit_date", "n_lines"]],
            hide_index=True,
            column_config={"visit_date": date_column, "n_lines": "Услуг"},
        )

    draft_panel = message_col.container(border=True, key="draft-panel")

templates = {
    "1. Без оплат (только осмотры)": (
        "В истории есть осмотр, оплаченных визитов пока нет.",
        "Если после осмотра у вас остались вопросы, напишите нам. "
        "Поможем уточнить информацию или записаться на повторный приём.",
    ),
    "2. Лечение брошено": (
        "В истории есть признаки незавершённого лечения. "
        f"Последний визит был {days} дн. назад.",
        "Если хотите обсудить, как продолжить лечение, напишите нам. "
        "Поможем связаться с вашим врачом.",
    ),
    "3. VIP": (
        f"По истории оплат пациент относится к VIP-сегменту. Оплаченных визитов — {paid_visits}.",
        "Спасибо, что выбираете нашу клинику. Если планируете визит, напишите нам. "
        "Поможем подобрать удобное время и учтём ваши пожелания.",
    ),
    "5. Разовые, не вернулись": (
        f"Оплаченных визитов — {paid_visits}. С последнего прошло {days} дн.",
        "Если после визита остались вопросы, напишите нам. "
        "А если хотите записаться снова, поможем подобрать удобное время.",
    ),
    "6. Только гигиена": (
        "Пациент приходил на профессиональную гигиену.",
        "Если хотите заодно проверить, всё ли в порядке с зубами, "
        "напишите нам. Подберём удобное время для осмотра.",
    ),
    "7. Семьи с детьми": (
        "В истории пациента есть детские услуги.",
        "Если хотите записаться на приём вместе с ребёнком, напишите нам. "
        "Постараемся подобрать удобное для всей семьи время.",
    ),
    "8. Активные": (
        f"Последний визит был {days} дн. назад. Оплаченных визитов — {paid_visits}.",
        "Спасибо за недавний визит! Если остались вопросы или хотите заранее "
        "выбрать время для следующего приёма, мы на связи.",
    ),
    "9. Спящие": (
        f"Пациент уже обращался в клинику. С последнего визита прошло {days} дн.",
        "Если вы планировали вернуться на осмотр, поможем выбрать удобное время. "
        "Напишите нам, когда вам будет удобно.",
    ),
    "10. Потерянные": (
        f"Последний визит был {days} дн. назад.",
        "Если вы снова ищете стоматолога, будем рады помочь с записью в нашу клинику. "
        "Напишите нам, если хотите уточнить расписание или задать вопрос.",
    ),
}

draft_panel.subheader("Черновик сообщения")

if segment in templates:
    reason, message = templates[segment]
    with draft_panel.container(key="contact-reason"):
        st.markdown("**Повод связаться**")
        st.write(reason)

    drafts = segment_patients[["patient_id", "first_name"]].copy()
    drafts["Текст"] = (
        "Здравствуйте, " + drafts["first_name"] + "! Это клиника «Ильфа». " + message
    )

    mode = "Шаблон"
    if api_key:
        mode = draft_panel.radio("Режим черновика", ["Groq", "Шаблон"], horizontal=True)

    draft_key = (patient_id, segment, mode)
    if draft_panel.button("Сформировать черновик", type="primary"):
        patient_draft = drafts[drafts["patient_id"] == patient_id]
        text = patient_draft["Текст"].iloc[0]
        source = "Шаблон"

        if mode == "Groq":
            try:
                with draft_panel, st.spinner("Готовим черновик…"):
                    with Groq(api_key=api_key, timeout=10.0, max_retries=0) as client:
                        result = client.chat.completions.create(
                            model="openai/gpt-oss-120b",
                            messages=[
                                {
                                    "role": "system",
                                    "content": (
                                        "Переформулируй шаблон сообщения стоматологической клиники "
                                        "простым, доброжелательным русским языком. "
                                        "Используй только смысл исходного шаблона. "
                                        "Верни только основной текст сообщения, без приветствия "
                                        "и подписи, до трёх коротких предложений."
                                    ),
                                },
                                {"role": "user", "content": message},
                            ],
                            reasoning_effort="low",
                            max_completion_tokens=512,
                        )

                if result.choices:
                    ai_text = (result.choices[0].message.content or "").strip()
                    if ai_text:
                        first_name = patient["first_name"]
                        text = f"Здравствуйте, {first_name}! Это клиника «Ильфа». {ai_text}"
                        source = "Groq"
            except APIError:
                source = "Шаблон (Groq недоступен)"

        st.session_state["message_draft"] = (draft_key, text, source)

    saved_draft = st.session_state.get("message_draft")
    if saved_draft and saved_draft[0] == draft_key:
        draft_panel.caption(f"Источник: {saved_draft[2]}")
        draft_panel.text_area("Текст сообщения", value=saved_draft[1], height=135)

    excel_table = drafts[["patient_id", "Текст"]].rename(
        columns={"patient_id": "Пациент"}
    )
    excel_table.insert(1, "Сегмент", segment)

    excel = BytesIO()
    excel_table.to_excel(excel, index=False, engine="openpyxl")
    draft_panel.download_button(
        "Скачать Excel",
        data=excel.getvalue(),
        file_name="черновики.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
else:
    draft_panel.write("Для этого сегмента пока нет шаблона сообщения.")
