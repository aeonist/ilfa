from pathlib import Path

import pandas as pd

DATA_DIR = Path("data")
VISIT_COLUMNS = ["visit_id", "visit_date", "last_name", "first_name", "sex", "comment"]
LINE_COLUMNS = ["visit_id", "service_name", "doctor", "quantity", "price", "amount"]


def parse_file(path):
    sheet = pd.read_excel(
        path, header=None, dtype=object, keep_default_na=False, engine="xlrd"
    )
    sheet = sheet.reindex(columns=range(5), fill_value="")
    labels = sheet[0].astype(str).str.strip()

    service_headers = labels[labels == "Наименование"]
    service_row = service_headers.index[0] if not service_headers.empty else len(sheet)
    header = dict(zip(labels.iloc[:service_row], sheet[1].iloc[:service_row]))

    if "№" not in header or "Дата визита" not in header:
        raise ValueError("Missing visit ID or visit date")

    visit_id = int(float(header["№"]))
    visit_date = header["Дата визита"]
    if isinstance(visit_date, str):
        visit_date = visit_date.strip()

    visit = {
        "visit_id": visit_id,
        "visit_date": pd.to_datetime(visit_date, format="%d.%m.%Y").date(),
        "last_name": str(header.get("Фамилия", "")).strip(),
        "first_name": str(header.get("Имя", "")).strip(),
        "sex": str(header.get("Пол", "")).strip(),
        "comment": str(header.get("Комментарий", "")).strip(),
    }

    services = sheet.loc[(sheet.index > service_row) & (labels != "")].copy()
    services.columns = LINE_COLUMNS[1:]
    services.insert(0, "visit_id", visit_id)

    names = labels.loc[services.index]
    services["service_name"] = (
        names.str.replace(r"\s+", " ", regex=True).str.rstrip(",").str.strip()
    )
    services["doctor"] = services["doctor"].astype(str).str.strip()

    for column in ["quantity", "price", "amount"]:
        services[column] = services[column].replace("", "0").astype(float)

    return visit, services


def main():
    visits = []
    service_tables = []
    errors = []

    for path in sorted((DATA_DIR / "anonymized").iterdir()):
        if path.suffix.lower() != ".xls":
            continue

        try:
            visit, services = parse_file(path)
        except Exception as error:
            errors.append((path.name, str(error)))
            continue

        visits.append(visit)
        service_tables.append(services)

    visits_df = pd.DataFrame(visits, columns=VISIT_COLUMNS)
    lines_df = (
        pd.concat(service_tables, ignore_index=True)
        if service_tables
        else pd.DataFrame(columns=LINE_COLUMNS)
    )

    visits_df.to_csv(DATA_DIR / "visits.csv", index=False)
    lines_df.to_csv(DATA_DIR / "visit_lines.csv", index=False)

    patient_count = len(visits_df[["last_name", "first_name"]].drop_duplicates())
    revenue_millions = lines_df["amount"].sum() / 1_000_000

    print(f"Visits: {len(visits_df):,}")
    print(f"Unique patients: {patient_count:,}")
    print(f"Revenue: RUB {revenue_millions:,.1f} million")
    print(f"Files with errors: {len(errors):,}")

    for filename, message in errors[:5]:
        print(f"  {filename}: {message}")


if __name__ == "__main__":
    main()
