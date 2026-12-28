"""Render the reviewed home-monitoring assessment as a separate PDF."""

from datetime import date, datetime, time
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (
    BaseDocTemplate, Image, NextPageTemplate, PageBreak, Paragraph, Spacer, Table, TableStyle,
)

from .chart_data import ChartData, PressurePoint, PulsePoint
from .home_assessment import assessment_session_label, assessment_warnings, validate_report_assessment
from .report_chart import AssessmentChart
from .report_pdf import (
    BOLD, BODY_FONT_SIZE, FONT, NAVY, _report_page_templates, _report_table_style, check_text, display_date,
    register_report_fonts, rounded_average,
)
from .targets import validate_targets


def assessment_chart_data(assessment, start, end, *, session_averages=False):
    groups = {}
    for reading in assessment.candidates:
        day = reading.assessment_day
        if reading.timestamp not in assessment.selected or not start <= day <= end:
            continue
        if session_averages:
            if reading.session_date != day or reading.session_period not in ("morning", "evening"):
                continue
            hour = 6 if reading.session_period == "morning" else 18
        else:
            hour = 12
        groups.setdefault(datetime.combine(day, time(hour)), []).append(reading)

    pressure, pulse = [], []
    for timestamp, readings in sorted(groups.items()):
        count = len(readings)
        day = timestamp.date()
        pressure.append(PressurePoint(
            timestamp, sum(r.systolic for r in readings) / count, sum(r.diastolic for r in readings) / count,
            day, day, count,
        ))
        pulse.append(PulsePoint(timestamp, sum(r.pulse for r in readings) / count))
    count = sum(point.reading_count for point in pressure)
    return ChartData(start, end, "day", tuple(pressure), tuple(pulse), count, count, (), True)


def build_assessment_report_pdf(data, destination):
    assessment = data.options.assessment
    if assessment is None:
        raise ValueError("Calculate and review the assessment before generating a report.")
    validate_report_assessment(assessment, data, allow_overnight=True)
    if data.targets is not None:
        validate_targets(data.targets)
    register_report_fonts()
    normal = ParagraphStyle(
        "assessment-report", fontName=FONT, fontSize=BODY_FONT_SIZE, leading=12, textColor=NAVY, wordWrap="CJK",
    )
    section_style = ParagraphStyle(
        "assessment-section", parent=normal, fontName=BOLD, fontSize=11, leading=14,
        spaceBefore=8, spaceAfter=5, keepWithNext=True,
    )
    title_style = ParagraphStyle("assessment-title", parent=normal, fontName=BOLD, fontSize=19, leading=22)

    def text(value, style=normal):
        return Paragraph(check_text(str(value)), style)

    def section(value):
        return text(value, section_style)

    def table(headers, rows, widths):
        result = Table(
            [[text(value) for value in headers]] + [[text(value) for value in row] for row in rows],
            colWidths=widths, repeatRows=1, splitInRow=1, hAlign="LEFT",
        )
        result.setStyle(_report_table_style())
        return result

    document = BaseDocTemplate(
        str(destination), pagesize=A4, leftMargin=48, rightMargin=48, topMargin=36, bottomMargin=40,
        title="Home monitoring assessment", author="MeaTabularBP",
    )

    document.addPageTemplates(_report_page_templates())
    width = A4[0] - 108
    logo = Path(__file__).parent / "assets" / "report_logo.png"
    heading = Table([[
        [text("Home monitoring assessment", title_style), text("Patient-maintained record for review by your GP")],
        Image(str(logo), width=76, height=76),
    ]], colWidths=[width - 84, 84])
    heading.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))

    def details(items):
        return "\n".join(f"{label}: {value}" for label, value in items if value)

    patient, gp = data.patient, data.gp
    patient_text = details((
        ("Name", patient.name), ("Date of birth", display_date(date.fromisoformat(patient.date_of_birth))),
        ("Address", ", ".join(filter(None, (patient.address_line_1, patient.address_line_2, patient.town_city,
                                            patient.county, patient.postcode)))),
        ("Telephone", patient.telephone), ("Email", patient.email), ("CHI number", patient.chi_number),
        ("Health reference", patient.health_reference),
    ))
    gp_text = details((
        ("General practitioner", gp.practitioner_name), ("Practice", gp.practice_name),
        ("Address", ", ".join(filter(None, (gp.address_line_1, gp.address_line_2, gp.town_city,
                                            gp.county, gp.postcode)))),
        ("Telephone", gp.telephone), ("Email", gp.email),
    )) if gp is not None else "Not supplied"
    period = f"{display_date(assessment.start)} to {display_date(assessment.end)} (inclusive)"
    average = assessment.average
    average_text = f"{average[0]}/{average[1]} mmHg" if average is not None else "Unavailable"
    selected = [reading for reading in assessment.candidates if reading.timestamp in assessment.selected]
    excluded = sum(assessment.disposition(reading) == "Excluded: day 1" for reading in assessment.candidates)
    story = [
        heading,
        text(f"Assessment period: {period}    |    Generated: {data.generated_at.strftime('%d/%m/%Y %H:%M')}"),
        section("Patient and general practitioner details"),
        table(("Patient", "General practitioner"), [(patient_text, gp_text or "Not supplied")], [width / 2] * 2),
        section("Home monitoring assessment summary"),
        text("Patient-selected, descriptive assessment for review by a clinician; not a diagnosis. "
             "Day 1 is excluded from the assessment average."),
        Spacer(1, 4),
        table(("Assessment result", "Readings reviewed", "Included in average"), [(
            average_text, f"{len(selected)} selected; {len(assessment.candidates) - len(selected)} not selected",
            f"{len(assessment.included)} readings; {excluded} excluded on day 1",
        )], [width * .31, width * .32, width * .37]),
    ]
    if data.targets is not None:
        story.append(text(
            f"Current agreed reference values: {data.targets.systolic}/{data.targets.diastolic} mmHg. "
            "Reference lines are visual guides, not a diagnosis."
        ))
    else:
        story.append(text("No agreed reference values are saved; save them in Settings to show reference lines."))
    story.extend([
        section("Daily morning and evening sessions"),
        text("Values are means of selected readings assigned to matching sessions. Unassigned and date-mismatched "
             "readings are not in this table but remain in the assessment where selected."),
        Spacer(1, 4),
    ])
    daily = []
    for ordinal in range(assessment.start.toordinal(), assessment.end.toordinal() + 1):
        day = date.fromordinal(ordinal)
        means = []
        for period_name in ("morning", "evening"):
            group = [reading for reading in selected if reading.assessment_day == day
                     and reading.session_date == day and reading.session_period == period_name]
            means.append(
                f"{rounded_average([r.systolic for r in group])}/{rounded_average([r.diastolic for r in group])}"
                if group else "-"
            )
        daily.append((str(ordinal - assessment.start.toordinal() + 1), display_date(day), *means,
                      "Excluded: day 1" if day == assessment.start else "Included when selected"))
    story.append(table(("Day", "Date", "Morning BP", "Evening BP", "Assessment"), daily,
                       [width * .08, width * .20, width * .21, width * .21, width * .30]))
    story.append(section("Assessment review notes"))
    story.extend(text(warning) for warning in assessment_warnings(assessment))

    story.append(NextPageTemplate("landscape"))
    for session_averages in (False, True):
        for ordinal in range(assessment.start.toordinal(), assessment.end.toordinal() + 1, 7):
            chart_start = date.fromordinal(ordinal)
            chart_end = date.fromordinal(min(ordinal + 6, assessment.end.toordinal()))
            chart_data = assessment_chart_data(
                assessment, chart_start, chart_end, session_averages=session_averages,
            )
            story.extend([
                PageBreak(),
                section("Morning and evening averages" if session_averages else "Daily averages"),
                text(f"Patient: {patient.name} | Date of birth: {display_date(date.fromisoformat(patient.date_of_birth))} "
                     f"| Assessment period: {period}"),
                text(
                    f"Chart period: {display_date(chart_start)} to {display_date(chart_end)}. "
                    + ("AM/PM means combine selected readings in matching sessions, weighted per reading. "
                       "Unassigned or date-mismatched readings are omitted; gaps indicate no selected readings."
                       if session_averages else
                       "Means use all selected readings for each monitoring day.")
                    + " Day 1 is shown but excluded from the assessment summary average. "
                    "Automatic sessions use their tracking day, including overnight readings."
                    " Dotted connectors show shifted pulse; rings mark overlaps."
                ),
                text(
                    f"Dashed reference lines: systolic {data.targets.systolic} mmHg; "
                    f"diastolic {data.targets.diastolic} mmHg. Current agreed values apply throughout the chart."
                    if data.targets is not None else
                    "Reference lines are unavailable. Save your agreed values in Settings, then generate a new preview."
                ),
                AssessmentChart(data, chart_data, session_averages=session_averages),
            ])
    story.extend([NextPageTemplate("portrait"), PageBreak()])
    if data.medications:
        story.extend([
            section("Medication register"),
            text("Patient-entered register as currently saved, including archived entries."),
            Spacer(1, 4),
            table(("Medication", "Strength", "Schedule", "Start", "End", "Status"), [
                (m.name, m.strength or "-", m.schedule or "-",
                 display_date(date.fromisoformat(m.start_date)) if m.start_date else "-",
                 display_date(date.fromisoformat(m.end_date)) if m.end_date else "-", m.status.title())
                for m in data.medications
            ], [width * .22, width * .13, width * .19, width * .16, width * .16, width * .14]),
        ])
    if data.events:
        story.extend([
            section("Patient-reported medication events"),
            text("These entries and their notes are patient-reported and unverified. No entry does not imply "
                 "a missed dose or non-compliance."),
            Spacer(1, 4),
            table(("Date", "Medication", "Reported", "Time", "Notes"), [
                (display_date(date.fromisoformat(e.event.event_date)), e.medication_name,
                 e.event.reported_status.replace("_", " ").title(), e.event.actual_time or "-", e.event.notes or "-")
                for e in data.events
            ], [width * .15, width * .23, width * .16, width * .11, width * .35]),
        ])
    story.extend([
        section("Reviewed assessment readings"),
        text("All loaded readings are listed, including readings not selected. Assigned readings are grouped "
             "only within the same session and assessment disposition."),
        Spacer(1, 4),
    ])
    groups = {}
    for reading in assessment.candidates:
        disposition = assessment.disposition(reading)
        key = (reading.assessment_day, reading.session_id, disposition,
               reading.timestamp if reading.session_id is None else None)
        groups.setdefault(key, []).append(reading)
    rows = []
    for (day, _session_id, disposition, _unassigned), group in groups.items():
        for index in range(0, len(group), 2):
            pair = group[index:index + 2]
            values = [f"{r.timestamp:%d/%m/%Y %H:%M}\n{r.systolic}/{r.diastolic}" for r in pair]
            rows.append((display_date(day), assessment_session_label(pair[0]), values[0],
                         values[1] if len(values) == 2 else "-", disposition))
    story.append(table(("Monitoring day", "Assigned session", "First BP", "Second BP", "Assessment"), rows,
                       [width * .16, width * .24, width * .20, width * .20, width * .20]))
    document.build(story)
