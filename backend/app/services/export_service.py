import csv
from collections import defaultdict
from io import BytesIO, StringIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.core import (
    Brand,
    Employee,
    Pod,
    Process,
    Roster,
    RosterConflict,
    RosterEntry,
)
from app.services.coverage_validator import compute_coverage_matrix


def _roster_entries(db: Session, roster_id: int) -> list[tuple]:
    return list(db.execute(
        select(RosterEntry, Employee, Brand, Process, Pod)
        .join(Employee, Employee.id == RosterEntry.employee_id)
        .join(Brand, Brand.id == RosterEntry.brand_id)
        .join(Process, Process.id == RosterEntry.process_id)
        .outerjoin(Pod, Pod.id == Employee.pod_id)
        .where(RosterEntry.roster_id == roster_id)
        .order_by(RosterEntry.date, Employee.full_name, Brand.name, Process.name)
    ))


def build_roster_csv(db: Session, roster: Roster) -> bytes:
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow([
        "Employee name",
        "Employee ID",
        "Pod",
        "Brand",
        "Process",
        "Date",
        "Roster status",
        "Shift start",
        "Shift end",
    ])
    for entry, employee, brand, process, pod in _roster_entries(db, roster.id):
        writer.writerow([
            employee.full_name,
            employee.employee_code,
            pod.name if pod else "",
            brand.name,
            process.name,
            entry.date.isoformat(),
            entry.status,
            entry.shift_start,
            entry.shift_end,
        ])
    return output.getvalue().encode("utf-8-sig")


def build_roster_excel(db: Session, roster: Roster) -> bytes:
    entries = _roster_entries(db, roster.id)
    workbook = Workbook()
    monthly = workbook.active
    monthly.title = "Monthly Roster"
    monthly.append([
        "Employee name", "Employee ID", "Pod", "Brand", "Process",
        "Date", "Roster status", "Shift start", "Shift end",
    ])
    for entry, employee, brand, process, pod in entries:
        monthly.append([
            employee.full_name, employee.employee_code, pod.name if pod else "",
            brand.name, process.name, entry.date, entry.status,
            entry.shift_start, entry.shift_end,
        ])

    employee_summary = defaultdict(lambda: {"name": "", "pod": "", "shifts": 0, "days": set(), "brands": set(), "processes": set()})
    brand_summary = defaultdict(lambda: {"shifts": 0, "employees": set(), "processes": set()})
    process_summary = defaultdict(lambda: {"shifts": 0, "employees": set()})
    for entry, employee, brand, process, pod in entries:
        employee_row = employee_summary[employee.id]
        employee_row["name"] = employee.full_name
        employee_row["pod"] = pod.name if pod else ""
        employee_row["shifts"] += 1
        employee_row["days"].add(entry.date)
        employee_row["brands"].add(brand.name)
        employee_row["processes"].add(process.name)
        brand_summary[brand.name]["shifts"] += 1
        brand_summary[brand.name]["employees"].add(employee.id)
        brand_summary[brand.name]["processes"].add(process.name)
        process_summary[(brand.name, process.name)]["shifts"] += 1
        process_summary[(brand.name, process.name)]["employees"].add(employee.id)

    sheet = workbook.create_sheet("Employee Summary")
    sheet.append(["Employee", "Pod", "Shifts", "Working days", "Brands", "Processes"])
    for row in employee_summary.values():
        sheet.append([row["name"], row["pod"], row["shifts"], len(row["days"]), len(row["brands"]), len(row["processes"])])

    sheet = workbook.create_sheet("Brand Summary")
    sheet.append(["Brand", "Shifts", "Employees", "Processes"])
    for name, row in sorted(brand_summary.items()):
        sheet.append([name, row["shifts"], len(row["employees"]), len(row["processes"])])

    sheet = workbook.create_sheet("Process Summary")
    sheet.append(["Brand", "Process", "Shifts", "Employees"])
    for (brand_name, process_name), row in sorted(process_summary.items()):
        sheet.append([brand_name, process_name, row["shifts"], len(row["employees"])])

    sheet = workbook.create_sheet("Coverage Report")
    sheet.append(["Date", "Brand", "Process", "Required", "Actual", "Coverage status"])
    for item in compute_coverage_matrix(db, roster.id):
        sheet.append([
            item["date"], item["brand_name"], item["process_name"],
            item["required_staffing"], item["actual_staffing"], item["coverage_status"],
        ])

    sheet = workbook.create_sheet("Conflict Report")
    sheet.append(["Date", "Severity", "Type", "Brand ID", "Process ID", "Employee ID", "Explanation", "Resolution"])
    conflicts = db.scalars(select(RosterConflict).where(
        RosterConflict.roster_id == roster.id
    ).order_by(RosterConflict.date, RosterConflict.id))
    for conflict in conflicts:
        sheet.append([
            conflict.date, conflict.severity, conflict.conflict_type,
            conflict.brand_id, conflict.process_id, conflict.employee_id,
            conflict.explanation, conflict.resolution_status,
        ])

    header_fill = PatternFill(fill_type="solid", fgColor="173B57")
    header_font = Font(color="FFFFFF", bold=True)
    for worksheet in workbook.worksheets:
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions
        for cell in worksheet[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(vertical="center")
        for column_cells in worksheet.columns:
            column_index = column_cells[0].column
            max_width = max(
                (len(str(cell.value)) for cell in column_cells if cell.value is not None),
                default=8,
            )
            worksheet.column_dimensions[get_column_letter(column_index)].width = min(max_width + 2, 55)

    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
