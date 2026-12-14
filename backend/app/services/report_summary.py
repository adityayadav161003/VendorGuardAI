"""Plain-language explanations derived only from recorded checks."""
from html import escape

AREAS = {
    "identity": "Tax identity", "documents": "Document consistency",
    "financial": "Banking and invoices", "operational": "Company registration",
    "network": "Business connections", "reputation": "Reputation",
}


def overview(report):
    findings = report.key_findings
    ids = {f.id for f in findings}
    messages = [f.message for f in findings]
    def has(text):
        return any(text in m for m in messages)

    issues, actions = [], []

    def flag(condition, description, action):
        if condition:
            issues.append(description)
            actions.append(action)

    flag(has("CIN - NAME MISMATCH") or any(f.conflict_type == "CONFLICTING_CIN" for f in findings),
         "The company name or registration number differs between records.",
         "Separate any files belonging to other companies. Confirm the legal name and company number before rerunning the checks.")
    flag(has("PDF signature - INVALID"), "A signed PDF failed its integrity check.",
         "Ask the issuer for a fresh signed copy and verify it directly.")
    flag("kf-id-mismatch" in ids, "The tax numbers on the documents disagree.",
         "Request matching tax records and confirm them with the issuer.")
    flag("kf-bank-mismatch" in ids, "The account holder and supplier names differ.",
         "Confirm the account holder with the supplier through a known contact before paying.")
    flag("kf-cert-expired" in ids, "A certificate has expired.",
         "Request a current certificate and check its expiry date.")
    flag("kf-doc-conflict" in ids and not any(f.conflict_type == "CONFLICTING_CIN" for f in findings),
         "The submitted records contain conflicting details.",
         "Compare the conflicting fields in the evidence section and request corrected records.")
    flag(any(" - INVALID -" in m and "PDF signature" not in m for m in messages),
         "An identifier failed a format or checksum check.",
         "Compare the extracted identifier with the original and confirm it with the issuing authority.")
    flag("kf-unreadable" in ids or has("Coverage - REVIEW"),
         "Some pages could not be read or fell outside the processing limit.",
         "Review any skipped pages and request a clear copy if text is missing.")
    flag(has("PDF signature - INCONCLUSIVE"), "A PDF signature could not be confirmed.",
         "Check the signature with the issuer or a trusted PDF reader.")
    flag("kf-price-anomaly" in ids, "An invoice amount falls outside the usual range.",
         "Compare the invoice with the agreed price and quantity.")
    flag("kf-network-signal" in ids, "The supplier shares a connection with another business.",
         "Confirm the relationship with the supplier before drawing conclusions.")
    flag("kf-cert-expiring" in ids, "A certificate expires soon.",
         "Ask for a renewal date and request the replacement when available.")
    flag(has("LEGAL_NAME - REVIEW"), "A name differs from the supplier profile.",
         "Check the legal name against the original registration record.")
    if any(c.status == "CONTRADICTED" for c in report.claims):
        flag(True, "A statement in the analysis conflicts with its source.",
             "Review the conflicting statement and its source before relying on it.")
    if not issues and any(f.severity in ("warning", "danger") and f.category != "Assessment" for f in findings):
        flag(True, "At least one check needs a closer look.",
             "Read the flagged evidence below and confirm it with the supplier.")
    if report.data_source == "DEMO_FIXTURES":
        return dict(title="Practice report", tone="review", reason="This example uses sample records. It cannot support a real supplier decision.",
                    steps=["Create a supplier profile and upload genuine documents."], facts=issues[:3] or ["These findings come from example records."])
    missing = [label.lower() for key, label in AREAS.items() if getattr(report.risk_breakdown, key, None) is None]
    facts = issues[:]
    if has("CIN - NAME MATCH") and not has("CIN - NAME MISMATCH"):
        facts.append("The company number and supplier name match the GLEIF business directory.")
    if has("IFSC - BRANCH FOUND"):
        facts.append("The bank branch exists. The account holder still needs confirmation.")
    if has("PAN - FORMAT ONLY"):
        facts.append("The PAN follows the expected format. Its issuer has not confirmed it.")
    if missing and report.document_count:
        facts.append("Not scored due to missing evidence: " + ", ".join(missing) + ".")
    if not report.document_count:
        return dict(title="Request documents", tone="review",
                    reason="There are no supplier documents to check yet.",
                    facts=["No trust score is available."],
                    steps=["Ask for a registration certificate, tax records and proof of the supplier's bank account."])
    if not facts:
        facts.append("The automated checks found no conflicts in the fields they could compare.")
    if report.risk_score is None:
        title, tone = ("Resolve the conflict", "hold") if issues and (
            has("CIN - NAME MISMATCH") or has("PDF signature - INVALID")
            or any(f.conflict_type == "CONFLICTING_CIN" for f in findings)) else ("More evidence needed", "review")
        reason = ("The score is on hold until the conflicting evidence is resolved." if tone == "hold"
                  else "The available evidence is too limited to give this supplier a score.")
    elif report.risk_level == "HIGH" or any(f.severity == "danger" for f in findings):
        title, tone = "Pause approval", "hold"
        reason = "An important check needs attention. Resolve the flagged items before approving this supplier."
    elif report.assessment_state == "PROVISIONAL":
        title, tone = "Review before approval", "review"
        reason = "This is a partial score. It describes only the records we could assess. A high score can still leave important questions open."
    elif issues or report.risk_level != "LOW":
        title, tone = "Review the findings", "review"
        reason = "Confirm the outstanding details before making a decision."
    else:
        title, tone = "Ready for final review", "clear"
        reason = "The available checks show no blocking conflicts. A person should make the final decision."
    if missing or report.assessment_state == "PROVISIONAL":
        actions.append("Request any missing registration, tax and bank records, then run the checks again.")
    if not actions:
        actions.append("Compare the source documents with the findings and record your decision.")
    return dict(title=title, tone=tone, reason=reason, facts=facts[:3], steps=actions[:3])


def overview_html(report):
    view = overview(report)
    color = {"hold": "#a33828", "review": "#975211", "clear": "#206854"}[view["tone"]]
    score = "No score" if report.risk_score is None else f"{report.risk_score:g}/100"
    coverage = max(0, min(100, report.evidence_coverage))
    facts = "".join(f"<li>{escape(t)}</li>" for t in view["facts"])
    steps = "".join(f"<li>{escape(t)}</li>" for t in view["steps"])
    return f"""<section class="brief">
      <svg viewBox="0 0 135 116" width="128" role="img" aria-label="Documents under review">
        <circle cx="65" cy="56" r="53" fill="#d5ebde"/>
        <rect x="28" y="18" width="60" height="79" rx="5" fill="#93baa7" transform="rotate(-10 58 57)"/>
        <rect x="39" y="12" width="61" height="81" rx="6" fill="white" stroke="#17584e" stroke-width="2"/>
        <path d="M49 27h37M49 38h29M49 49h24" stroke="#4c8072" stroke-width="4"/>
        <path d="M97 87l22 21" stroke="#164b43" stroke-width="10" stroke-linecap="round"/>
        <circle cx="81" cy="71" r="23" stroke="#164b43" stroke-width="5" fill="#fff2cb"/>
        <path d="M81 58v15m0 5v5" stroke="{color}" stroke-width="5"/>
      </svg>
      <h2 style="color:{color}">{escape(view['title'])}</h2><p>{escape(view['reason'])}</p>
      <div style="clear:both"><strong>Trust score {score}</strong> &nbsp; · &nbsp; Evidence coverage {coverage:g}%</div>
      <progress value="{coverage}" max="100" aria-label="Evidence coverage"></progress>
      <p>Coverage shows how much information was available for the checks. It does not measure the chance of fraud.</p>
      <h3>What we found</h3><ul>{facts}</ul><h3>What to do next</h3><ol>{steps}</ol>
    </section>"""


def source_claims(report):
    """Separate report calculations and upload counts from statements about a supplier."""
    for claim in report.claims:
        text = claim.claim_text.strip()
        if text.startswith(f"{report.document_count} document(s) were submitted"):
            continue
        if text and text in (report.provisional_reason or ""):
            continue
        label = {"SUPPORTED": "Supported", "CONTRADICTED": "Conflicting evidence",
                 "INSUFFICIENT_EVIDENCE": "Needs confirmation"}.get(claim.status, "Needs confirmation")
        source = ""
        if claim.status in {"SUPPORTED", "CONTRADICTED"} and claim.evidence_snippet:
            source = f"{claim.source_doc_name or 'Source record'} - {claim.evidence_snippet[:220]}"
        yield label, text, source, claim.reviewer_state
