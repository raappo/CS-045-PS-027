import os
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)
from reportlab.graphics.shapes import Drawing, Rect, String, Line, Polygon


OUTPUT_PATH = os.path.join("docs", "CS-045_PS-027_Design_Document.pdf")

PRIMARY = colors.HexColor("#1B365D")
ACCENT = colors.HexColor("#2B6CB0")
LIGHT_BG = colors.HexColor("#F0F4F8")
BORDER = colors.HexColor("#CBD5E0")
TEXT_DARK = colors.HexColor("#1A202C")
TEXT_MUTED = colors.HexColor("#4A5568")
WATCH_BG = colors.HexColor("#FEFCBF")
DEFAULT_BG = colors.HexColor("#FED7D7")
SUCCESS_BG = colors.HexColor("#C6F6D5")


def draw_header_footer(canvas, doc):
    canvas.saveState()
    width, height = A4

    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.7)
    canvas.line(40, height - 36, width - 40, height - 36)
    canvas.setFont("Helvetica-Bold", 8.5)
    canvas.setFillColor(PRIMARY)
    canvas.drawString(40, height - 28, "TEAM CS-045  |  PS-027: MCA & RBF ENGINE")
    canvas.setFont("Helvetica", 8.5)
    canvas.setFillColor(TEXT_MUTED)
    canvas.drawRightString(width - 40, height - 28, "System Architecture & Business Rule Specification")

    canvas.line(40, 34, width - 40, 34)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(TEXT_MUTED)
    canvas.drawString(40, 22, "CHRIST University (6BTCS C)  •  10 SECONDS Capstone Project")
    canvas.drawRightString(width - 40, 22, f"Page {doc.page}")
    canvas.restoreState()


def build_class_diagram() -> Drawing:
    """Vector UML Class Diagram showing core entities and engines."""
    d = Drawing(515, 255)

    def draw_class_box(x, y, w, h, title, attrs, methods, header_color=PRIMARY):
        d.add(Rect(x, y, w, h, fillColor=colors.white, strokeColor=header_color, strokeWidth=1.2))
        d.add(Rect(x, y + h - 20, w, 20, fillColor=header_color, strokeColor=header_color, strokeWidth=1))
        d.add(String(x + 6, y + h - 14, title, fontName="Helvetica-Bold", fontSize=8.5, fillColor=colors.white))

        curr_y = y + h - 31
        for attr in attrs:
            d.add(String(x + 6, curr_y, attr, fontName="Helvetica", fontSize=7.2, fillColor=TEXT_DARK))
            curr_y -= 10

        d.add(Line(x, curr_y + 5, x + w, curr_y + 5, strokeColor=BORDER, strokeWidth=0.8))
        curr_y -= 5
        for m in methods:
            d.add(String(x + 6, curr_y, m, fontName="Helvetica-Oblique", fontSize=7.2, fillColor=ACCENT))
            curr_y -= 10

    draw_class_box(
        5, 135, 155, 112,
        "Merchant",
        [
            "+ merchant_id: str",
            "+ business_age_months: int",
            "+ history: list[HistoricalSettlement]",
            "+ primary_aggregator: str",
        ],
        [
            "+ six_month_avg() -> Decimal",
            "+ last_three_month_avg() -> Decimal",
            "+ avg_daily_settlement() -> Decimal",
        ],
    )

    draw_class_box(
        180, 135, 160, 112,
        "LoanAccount",
        [
            "+ loan_id: str",
            "+ advance_amount: Decimal",
            "+ factor_rate: Decimal",
            "+ repayment_cap: Decimal",
            "+ holdback_pct: Decimal",
            "+ status: LoanStatus",
            "+ missed_weeks: int",
        ],
        [
            "+ remaining_balance -> Decimal",
            "+ collection_ratio -> Decimal",
        ],
    )

    draw_class_box(
        355, 135, 155, 112,
        "DailyLedgerEntry",
        [
            "+ day_index: int",
            "+ event_date: date",
            "+ net_settlement: Decimal",
            "+ sweep_amount: Decimal",
            "+ mandate_debit: Decimal",
            "+ cumulative_collected: Decimal",
            "+ holdback_in_force: Decimal",
            "+ flags: list[str]",
        ],
        [],
    )

    draw_class_box(
        35, 10, 200, 95,
        "UnderwritingEngine (Aditya)",
        [
            "+ MIN_MONTHLY_AVG = 100000",
            "+ MAX_ADVANCE_CAP = 2500000",
        ],
        [
            "+ check_eligibility(m) -> list[str]",
            "+ size_advance(m) -> Decimal",
            "+ solve_holdback_and_term(cap, avg)",
            "+ generate_offer(m) -> OfferSheet",
        ],
        header_color=ACCENT,
    )

    draw_class_box(
        275, 10, 205, 95,
        "ServicingEngine (Adona)",
        [
            "+ TRUEUP_START = 60, STEP = 30",
            "+ WATCH_WEEKS = 2, DEFAULT_WEEKS = 4",
        ],
        [
            "+ run_daily_cycle(loan, event) -> Entry",
            "+ process_early_payoff(loan, day)",
            "+ process_renewal(loan, new_offer)",
            "+ process_refinance(loan, payoff_ltr)",
        ],
        header_color=ACCENT,
    )

    d.add(Line(160, 190, 180, 190, strokeColor=TEXT_MUTED, strokeWidth=1))
    d.add(Line(340, 190, 355, 190, strokeColor=TEXT_MUTED, strokeWidth=1))
    d.add(Line(135, 105, 220, 135, strokeColor=TEXT_MUTED, strokeWidth=1))
    d.add(Line(375, 105, 290, 135, strokeColor=TEXT_MUTED, strokeWidth=1))
    return d


def build_state_diagram() -> Drawing:
    """Vector Loan Lifecycle State Machine Diagram."""
    d = Drawing(515, 185)

    def state_node(x, y, w, h, label, sublabel, bg):
        d.add(Rect(x, y, w, h, rx=6, ry=6, fillColor=bg, strokeColor=PRIMARY, strokeWidth=1.1))
        d.add(String(x + w / 2, y + h - 15, label, textAnchor="middle", fontName="Helvetica-Bold", fontSize=8, fillColor=PRIMARY))
        if sublabel:
            d.add(String(x + w / 2, y + 6, sublabel, textAnchor="middle", fontName="Helvetica", fontSize=6.8, fillColor=TEXT_MUTED))

    def arrow(x1, y1, x2, y2, label="", lx=0, ly=0):
        d.add(Line(x1, y1, x2, y2, strokeColor=TEXT_DARK, strokeWidth=1))
        if abs(x2 - x1) >= abs(y2 - y1):
            dir_x = 1 if x2 > x1 else -1
            d.add(Polygon([x2, y2, x2 - 5 * dir_x, y2 + 3, x2 - 5 * dir_x, y2 - 3], fillColor=TEXT_DARK))
        else:
            dir_y = 1 if y2 > y1 else -1
            d.add(Polygon([x2, y2, x2 - 3, y2 - 5 * dir_y, x2 + 3, y2 - 5 * dir_y], fillColor=TEXT_DARK))
        if label:
            d.add(String(lx, ly, label, fontName="Helvetica-Bold", fontSize=6.8, fillColor=ACCENT))

    state_node(10, 115, 95, 36, "OFFERED", "BR-01..05 Passed", LIGHT_BG)
    state_node(150, 115, 105, 36, "ACTIVE", "Sweeps & True-ups", SUCCESS_BG)
    state_node(310, 115, 100, 36, "WATCH", "2 Missed Weeks", WATCH_BG)
    state_node(430, 115, 80, 36, "DEFAULT", "4 Missed (+5%)", DEFAULT_BG)

    state_node(65, 25, 110, 36, "CLOSED_PAID", "Cap 100% Collected", LIGHT_BG)
    state_node(200, 25, 115, 36, "EARLY_PAYOFF", "BR-10 (<90d / >=90d)", LIGHT_BG)
    state_node(345, 25, 130, 36, "RENEWED / REFI", "BR-11 (>=60% Cap)", LIGHT_BG)

    arrow(105, 133, 150, 133, "ACCEPT", 112, 138)
    arrow(255, 138, 310, 138, "BR-09 (2w)", 264, 143)
    arrow(310, 123, 255, 123, "Catch-up", 266, 112)
    arrow(410, 133, 430, 133, "4w", 413, 138)

    arrow(175, 115, 125, 61, "Balance=0", 102, 85)
    arrow(205, 115, 250, 61, "PAYOFF", 232, 85)
    arrow(235, 115, 385, 61, "RENEW / REFI", 322, 85)

    return d


def generate_pdf():
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    doc = SimpleDocTemplate(
        OUTPUT_PATH,
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=50,
        bottomMargin=46,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=PRIMARY,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "DocSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=TEXT_MUTED,
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "H2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=16,
        textColor=PRIMARY,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=TEXT_DARK,
        spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "Cell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=10.5,
        textColor=TEXT_DARK,
    )
    cell_bold = ParagraphStyle(
        "CellBold",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=PRIMARY,
    )

    story = []

    story.append(Paragraph("PS-027: Merchant Cash Advance & Revenue-Based Financing Engine", title_style))
    story.append(
        Paragraph(
            "System Design Document, Domain Architecture & Business Rule Register  |  Team CS-045 (6BTCS C)",
            subtitle_style,
        )
    )

    story.append(Paragraph("1. Project Overview & Module Ownership", h2_style))
    story.append(
        Paragraph(
            "This engine automates alternative lending underwriting, daily settlement holdback sweeps, mid-term true-ups, "
            "weekly minimum NACH mandate enforcement, delinquency escalation, early payoff discounts, and merchant renewals/refinancing. "
            "Per the 13 November team update removing Adityan S Pillai (2460312), all modules are owned by the two active members of Team CS-045:",
            body_style,
        )
    )

    ownership_data = [
        [
            Paragraph("<b>Team Member</b>", cell_bold),
            Paragraph("<b>Owned Packages / Files</b>", cell_bold),
            Paragraph("<b>Rule IDs</b>", cell_bold),
            Paragraph("<b>Core Responsibilities</b>", cell_bold),
        ],
        [
            Paragraph("<b>Aditya V J</b><br/>Reg: 2460311<br/>aditya.vj@btech.christuniversity.in", cell_style),
            Paragraph("src/models.py<br/>src/origination/ingestor.py<br/>src/origination/underwriter.py<br/>src/origination/offer.py", cell_style),
            Paragraph("BR-01 to BR-05", cell_bold),
            Paragraph("Profile & 180-day settlement validation, eligibility checks, CV risk pricing, advance sizing, holdback step-calibration (120–270d), fee/GST & effective APR generation.", cell_style),
        ],
        [
            Paragraph("<b>Adona Mariya Salu</b><br/>Reg: 2460313<br/>adona.mariya@btech.christuniversity.in", cell_style),
            Paragraph("src/servicing/daily_job.py<br/>src/servicing/lifecycle.py<br/>src/servicing/ledger.py<br/>src/reports.py &amp; src/main.py", cell_style),
            Paragraph("BR-06 to BR-12", cell_bold),
            Paragraph("Disbursal activation, daily holdback sweeps, Day 60+30n true-ups, Monday weekly minimum mandate debits, WATCH/DEFAULT escalation, early payoff, renewal/refinance &amp; reporting.", cell_style),
        ],
    ]
    t_own = Table(ownership_data, colWidths=[125, 130, 65, 195], repeatRows=1)
    t_own.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT_BG),
                ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(t_own)
    story.append(Spacer(1, 8))

    story.append(Paragraph("2. Domain Glossary", h2_style))
    glossary_rows = [
        [Paragraph("<b>Term</b>", cell_bold), Paragraph("<b>Operational Definition in PS-027</b>", cell_bold)],
        [Paragraph("Net Settlement", cell_style), Paragraph("Daily payout credited by the payment aggregator after deducting Merchant Discount Rate (MDR) and customer refunds.", cell_style)],
        [Paragraph("Factor Rate", cell_style), Paragraph("Fixed multiplier (1.12, 1.18, or 1.25) determined by monthly settlement Coefficient of Variation (CV). Replaces compounding interest.", cell_style)],
        [Paragraph("Repayment Cap", cell_style), Paragraph("Total fixed receivable obligation equal to Sanctioned Advance × Factor Rate.", cell_style)],
        [Paragraph("Holdback %", cell_style), Paragraph("Percentage of each positive daily net settlement swept toward the Repayment Cap (default 12%, bounded within 8%–20%).", cell_style)],
        [Paragraph("Mid-Term True-Up", cell_style), Paragraph("Periodic collection pacing check on Day 60 and every 30 days thereafter that adjusts holdback by ±2 percentage points.", cell_style)],
        [Paragraph("NACH Mandate", cell_style), Paragraph("Automated bank debit triggered on Mondays when prior-week sweeps fall below 50% of expected weekly collections.", cell_style)],
    ]
    t_gloss = Table(glossary_rows, colWidths=[120, 395], repeatRows=1)
    t_gloss.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT_BG),
                ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(t_gloss)

    story.append(PageBreak())
    story.append(Paragraph("3. Domain Class Diagram", h2_style))
    story.append(
        Paragraph(
            "Core data entities use Python Decimal fields for deterministic financial arithmetic, cleanly separating "
            "Aditya's origination pipeline from Adona's post-disbursal servicing engine:",
            body_style,
        )
    )
    story.append(build_class_diagram())
    story.append(Spacer(1, 10))

    story.append(Paragraph("4. LoanAccount Lifecycle State Diagram", h2_style))
    story.append(
        Paragraph(
            "State transitions follow strict daily precedence (BR-12). Reaching 2 missed weeks moves an ACTIVE facility to WATCH "
            "(blocking renewals); 4 missed weeks accelerates the remaining cap plus a 5% penalty into terminal DEFAULT:",
            body_style,
        )
    )
    story.append(build_state_diagram())

    story.append(PageBreak())
    story.append(Paragraph("5. Business Rule Register (BR-01 to BR-12)", h2_style))

    br_rows = [
        [
            Paragraph("<b>ID</b>", cell_bold),
            Paragraph("<b>Rule Name</b>", cell_bold),
            Paragraph("<b>Specification &amp; Formula</b>", cell_bold),
            Paragraph("<b>Owner</b>", cell_bold),
        ],
        [Paragraph("BR-01", cell_bold), Paragraph("Eligibility", cell_style), Paragraph("History ≥ 6 months; 6-mo avg monthly settlement ≥ Rs 1,00,000; every month ≥ 40% of 6-mo avg; business age ≥ 12 months.", cell_style), Paragraph("Aditya", cell_style)],
        [Paragraph("BR-02", cell_bold), Paragraph("Advance Sizing", cell_style), Paragraph("Advance = min(6-mo avg, last 3-mo avg) × 1.2, capped at Rs 25,00,000.", cell_style), Paragraph("Aditya", cell_style)],
        [Paragraph("BR-03", cell_bold), Paragraph("Risk Band &amp; Factor", cell_style), Paragraph("Monthly CV ≤ 0.15 → 1.12; (0.15, 0.30] → 1.18; (0.30, 0.45] → 1.25; &gt; 0.45 → Ineligible. Cap = Advance × Factor.", cell_style), Paragraph("Aditya", cell_style)],
        [Paragraph("BR-04", cell_bold), Paragraph("Holdback &amp; Term", cell_style), Paragraph("Default 12%. Term = Cap / (Holdback × Avg Daily Settlement) must be in [120, 270] days; step holdback by 1% in [8%, 20%], else reduce Advance.", cell_style), Paragraph("Aditya", cell_style)],
        [Paragraph("BR-05", cell_bold), Paragraph("Fees &amp; Effective APR", cell_style), Paragraph("2% origination fee + 18% GST deducted at disbursal. Effective APR = ((Factor - 1) / Expected Term) × 365 × 100%.", cell_style), Paragraph("Aditya", cell_style)],
        [Paragraph("BR-06", cell_bold), Paragraph("Daily Sweep", cell_style), Paragraph("Sweep = floor(Holdback × Net Settlement), capped at remaining balance. Zero or negative net settlement sweeps Rs 0.", cell_style), Paragraph("Adona", cell_style)],
        [Paragraph("BR-07", cell_bold), Paragraph("Weekly Minimum", cell_style), Paragraph("On Mondays, if prior week sweeps &lt; 50% of (Cap / Term × 7), debit shortfall via mandate. Failed debit adds Rs 500 + 1 missed week.", cell_style), Paragraph("Adona", cell_style)],
        [Paragraph("BR-08", cell_bold), Paragraph("Mid-Term True-Up", cell_style), Paragraph("Checked only on Day 60 and every 30 days after. If collected &gt; 130% of plan → holdback -2% (floor 8%) next day; if &lt; 70% → +2% (cap 20%).", cell_style), Paragraph("Adona", cell_style)],
        [Paragraph("BR-09", cell_bold), Paragraph("Delinquency", cell_style), Paragraph("2 missed weeks → WATCH (no renewal). 4 missed weeks → DEFAULT (accelerates remaining cap + 5% penalty, stops sweeps, issues demand).", cell_style), Paragraph("Adona", cell_style)],
        [Paragraph("BR-10", cell_bold), Paragraph("Early Payoff", cell_style), Paragraph("Uncollected factor = (Cap - Advance) × (Remaining / Cap). Discount: 50% if day &lt; 90; 25% if day ≥ 90.", cell_style), Paragraph("Adona", cell_style)],
        [Paragraph("BR-11", cell_bold), Paragraph("Renewal &amp; Refinance", cell_style), Paragraph("Renewal allowed when collected ≥ 60% of Cap and no WATCH; nets old balance at 0% discount. Refinance requires payoff letter and caps advance at 1.0× monthly avg.", cell_style), Paragraph("Adona", cell_style)],
        [Paragraph("BR-12", cell_bold), Paragraph("Daily Precedence", cell_style), Paragraph("Order: (1) Daily sweep → (2) True-up (Day 60, 90, 120…) → (3) Weekly min (Mondays) → (4) Delinquency → (5) Term tracking (Term + 60d → REVIEW flag).", cell_style), Paragraph("Adona", cell_style)],
    ]
    t_br = Table(br_rows, colWidths=[45, 95, 325, 50], repeatRows=1)
    t_br.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT_BG),
                ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(t_br)
    story.append(Spacer(1, 10))

    story.append(Paragraph("6. Explicit Edge-Case Verification Matrix", h2_style))
    edge_rows = [
        [
            Paragraph("<b>EC#</b>", cell_bold),
            Paragraph("<b>Boundary Condition</b>", cell_bold),
            Paragraph("<b>Rule</b>", cell_bold),
            Paragraph("<b>Engine Handling &amp; Expected Output</b>", cell_bold),
        ],
        [Paragraph("EC-01", cell_bold), Paragraph("CV exactly 0.15 and 0.45", cell_style), Paragraph("BR-03", cell_style), Paragraph("Upper-inclusive thresholds: CV = 0.15 receives 1.12 factor; CV = 0.45 remains eligible at 1.25 factor.", cell_style)],
        [Paragraph("EC-02", cell_bold), Paragraph("Expected term exactly 270 days", cell_style), Paragraph("BR-04", cell_style), Paragraph("Term = 270.0 is inside [120, 270]; default 12% holdback is preserved with zero step adjustment.", cell_style)],
        [Paragraph("EC-03", cell_bold), Paragraph("Week with Rs 0 settlements on all 7 days", cell_style), Paragraph("BR-07", cell_style), Paragraph("Full 50% expected weekly target is debited via NACH mandate on Monday; failure logs Rs 500 + missed week.", cell_style)],
        [Paragraph("EC-04", cell_bold), Paragraph("True-up on Day 60 at exact 130% of plan", cell_style), Paragraph("BR-08", cell_style), Paragraph("Strict &gt; 130% check leaves holdback unchanged; no downward rate cut is triggered.", cell_style)],
        [Paragraph("EC-05", cell_bold), Paragraph("Early payoff on exact Day 90", cell_style), Paragraph("BR-10", cell_style), Paragraph("50% discount applies strictly before Day 90 (&lt; 90); Day 90 receives the 25% discount tier.", cell_style)],
        [Paragraph("EC-06", cell_bold), Paragraph("Renewal when collected is exact 60% of cap", cell_style), Paragraph("BR-11", cell_style), Paragraph("Inclusive ≥ 60% threshold approves renewal if status is not WATCH/DEFAULT.", cell_style)],
        [Paragraph("EC-07", cell_bold), Paragraph("Mandate debit failing on a Monday holiday", cell_style), Paragraph("BR-07", cell_style), Paragraph("Holiday flag on Monday does not waive NACH failure; Rs 500 fee and missed_weeks += 1 still apply.", cell_style)],
        [Paragraph("EC-08", cell_bold), Paragraph("Settlement with refunds making net negative", cell_style), Paragraph("BR-06", cell_style), Paragraph("Negative net payout is clamped to Rs 0 sweep; prior collected balance is never clawed back.", cell_style)],
    ]
    t_ec = Table(edge_rows, colWidths=[40, 165, 45, 265], repeatRows=1)
    t_ec.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT_BG),
                ("GRID", (0, 0), (-1, -1), 0.6, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(t_ec)

    doc.build(story, onFirstPage=draw_header_footer, onLaterPages=draw_header_footer)
    print(f"Generated {OUTPUT_PATH} successfully.")


if __name__ == "__main__":
    generate_pdf()
