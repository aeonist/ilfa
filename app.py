from io import BytesIO
from pathlib import Path

import pandas as pd
import streamlit as st

data_dir = Path(__file__).parent / "data"
if not (data_dir / "patients_segments.csv").exists():
    data_dir = Path(__file__).parent / "demo_data"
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

page = st.sidebar.radio("Раздел", ["Пациенты", "Аналитика"])

if page == "Аналитика":
    st.title("Аналитика")

    revenue = patients["revenue_clinic"].sum()
    revenue_text = f"{revenue / 1_000_000:.2f}".replace(".", ",")

    st.metric("Пациентов в архиве", len(patients))
    st.metric("Выручка за 12 месяцев", f"{revenue_text} млн ₽")

    st.subheader("Сегменты")
    summary = patients.groupby("segment")["revenue_clinic"].agg(
        ["count", "sum", "median"]
    )
    summary.columns = ["Пациентов", "Выручка, ₽", "Медианный LTV, ₽"]
    st.dataframe(summary.round(2))

    st.subheader("Выручка по месяцам")
    months = visits["visit_date"].dt.strftime("%Y-%m")
    monthly_revenue = visits.groupby(months)["visit_revenue_clinic"].sum()
    st.line_chart(monthly_revenue)

    st.subheader("Топ-10 услуг по выручке")
    service_rows = services[services["is_money_flow"] == 0]
    service_revenue = service_rows.groupby("service_name")["amount"].sum()
    top_services = service_revenue.nlargest(10).round(2)
    st.dataframe(top_services.rename("Выручка, ₽"))

    st.stop()

st.title("Пациенты")

segment_options = sorted(patients["segment"].unique())
default_segment = segment_options.index("5. Разовые, не вернулись")
segment = st.selectbox("Сегмент", segment_options, index=default_segment)

segment_patients = patients[patients["segment"] == segment]
st.metric("Пациентов в сегменте", len(segment_patients))

patient_options = sorted(segment_patients["patient_id"])
patient_id = st.selectbox("Пациент", patient_options)
patient = segment_patients[segment_patients["patient_id"] == patient_id].iloc[0]

days = int(patient["days_since_last_visit"])
paid_visits = int(patient["paid_visits"])

st.metric("Дней с последнего визита", days)
st.metric("Оплаченных визитов", paid_visits)

patient_visits = visits[visits["patient_id"] == patient_id]
patient_services = services[services["patient_id"] == patient_id]

st.subheader("Визиты")
st.dataframe(patient_visits[["visit_date", "n_lines"]])

st.subheader("Услуги")
st.dataframe(patient_services[["visit_date", "service_name", "doctor"]])

message = ""

if segment == "5. Разовые, не вернулись":
    reason = f"Оплаченных визитов — {paid_visits}. С последнего прошло {days} дн."
    message = (
        "Если после визита остались вопросы, напишите нам. "
        "А если хотите записаться снова, поможем подобрать удобное время."
    )

elif segment == "2. Лечение брошено":
    reason = (
        "В истории есть признаки незавершённого лечения. "
        f"Последний визит был {days} дн. назад."
    )
    message = (
        "Если хотите обсудить, как продолжить лечение, напишите нам. "
        "Поможем связаться с вашим врачом."
    )


if message:
    st.subheader("Черновик сообщения")
    st.write(reason)

    drafts = segment_patients[["patient_id", "first_name"]].copy()
    drafts["Текст"] = (
        "Здравствуйте, " + drafts["first_name"] + "! Это клиника «Ильфа». " + message
    )

    if st.button("Сформировать черновик"):
        patient_draft = drafts[drafts["patient_id"] == patient_id]
        st.text_area("Текст сообщения", value=patient_draft["Текст"].iloc[0], height=150)

    excel_table = drafts[["patient_id", "Текст"]].rename(columns={"patient_id": "Пациент"})
    excel_table.insert(1, "Сегмент", segment)

    excel = BytesIO()
    excel_table.to_excel(excel, index=False, engine="openpyxl")
    st.download_button(
        "Скачать Excel",
        data=excel.getvalue(),
        file_name="черновики.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
