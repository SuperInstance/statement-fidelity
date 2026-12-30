"""Render an audit report as Markdown. The JSON report is plain json.dumps."""

DETECTOR_TITLES = {
    "restatement": "Restatement detectors",
    "bundled_hypothesis": "Bundled-hypothesis detectors",
    "vacuity": "Vacuity detectors",
    "escape_hatch": "Escape-hatch detectors",
}

DETECTOR_BLURB = {
    "restatement":
        "Statements that are not the claim they are named for: type_of% "
        "wrappers, proof terms that replay a hypothesis, statements that are "
        "another declaration's type.",
    "bundled_hypothesis":
        "Prop definitions that package a conjunction or an existential and are "
        "then used as a hypothesis (the bundled-Prop pattern) or asserted "
        "as a conclusion.",
    "vacuity":
        "Empty quantifiers, empty carriers, tautological conjuncts, False "
        "hypotheses and True conclusions.",
    "escape_hatch":
        "sorry, axiom, native_decide, unsafe, skipKernelTC, Classical.epsilon "
        "used as an assertion, and the softer option surface.",
}


def render_markdown(res):
    meta = res["meta"]
    summ = res["summary"]
    lines = []
    a = lines.append
    a("# statement-fidelity -- formal-claim audit")
    a("")
    a("- **tool**: statement-fidelity v%s (stdlib-only Python)" % meta["version"])
    a("- **schema**: %s" % res["schema"])
    a("- **generated (UTC)**: %s" % meta["generated_utc"])
    a("- **inputs**: %s" % (", ".join(meta["inputs"]) or "-"))
    a("- **name resolution**: %s" % meta["name_resolution"])
    a("")
    a("> This is a structural probe battery, **not a proof checker**. It never")
    a("> asserts that a statement is faithful, vacuous, or proved. Every entry")
    a("> is a local mechanical fact (file, line, evidence) or a typed refusal.")
    a("")

    a("## Summary")
    a("")
    a("| metric | value |")
    a("|---|---|")
    a("| files | %d |" % summ["files"])
    a("| declarations | %d |" % summ["declarations"])
    a("| findings (all) | %d |" % summ["findings"])
    a("| detected | %d |" % summ["detected"])
    a("| refusals | %d |" % summ["refusals"])
    for k, v in sorted(summ["by_detector"].items()):
        a("| findings: %s | %d |" % (k, v))
    for k, v in sorted(summ["by_verdict"].items()):
        a("| verdict: %s | %d |" % (k, v))
    a("")

    for det, title in DETECTOR_TITLES.items():
        rows = [f for f in res["findings"] if f["detector"] == det]
        a("## %s" % title)
        a("")
        a(DETECTOR_BLURB.get(det, ""))
        a("")
        if not rows:
            a("_no sites found by the lexical detectors._")
            a("")
            continue
        a("| verdict | severity | kind | file:line | declaration | evidence |")
        a("|---|---|---|---|---|---|")
        for f in rows:
            a("| %s | %s | %s | %s:%d | %s | %s |" % (
                f["verdict"], f["severity"], f["kind"], f["file"], f["line"],
                f["decl"] or "-", (f["evidence"] or "").replace("|", "\\|")[:90]))
        a("")

    a("## Typed refusals")
    a("")
    if not res["refusals"]:
        a("_none._")
    else:
        a("The detector looked and could not decide, or had no input to look at.")
        a("")
        a("| detector | kind | file:line | declaration | why it refuses |")
        a("|---|---|---|---|---|")
        for f in res["refusals"]:
            a("| %s | %s | %s:%d | %s | %s |" % (
                f["detector"], f["kind"], f["file"], f["line"],
                f["decl"] or "-", (f["reason"] or "").replace("|", "\\|")[:110]))
    a("")

    a("## Coverage accounting")
    a("")
    cov = res["coverage"]
    a("- lines: %d total, **%d touched**, **%d untouched** (%s%%)." % (
        cov["lines_total"], cov["lines_touched"], cov["lines_untouched"],
        cov["coverage_percent"]))
    a("- 'touched' means the tool referenced that line (a declaration header or")
    a("  a finding site); it does not mean the line was semantically read.")
    a("")

    if res.get("expectations"):
        a("## Declaration expectations")
        a("")
        a("| declaration | expected | actual | match |")
        a("|---|---|---|---|")
        for e in res["expectations"]:
            a("| %s | %d | %s | %s |" % (
                e["name"], e["expected_line"], ",".join(map(str, e["actual_lines"])),
                "OK" if e["match"] else "MISMATCH"))
        a("")

    a("## Inputs")
    a("")
    a("| file | sha256 | lines | declarations |")
    a("|---|---|---|---|")
    for i in res["inputs"]:
        a("| %s | %s | %d | %d |" % (i["path"], i["sha256"][:16], i["lines"],
                                     i["declarations"]))
    a("")

    a("## Name-shadow probe (typed refusals only)")
    a("")
    a("| name | file | occurrences | declaring sites | verdict |")
    a("|---|---|---|---|---|")
    for e in res["shadow"]:
        a("| %s | %s | %d | %s | %s |" % (
            e["short_name"], e.get("file", "-"), e["occurrences"],
            ", ".join(str(x) for x in e["declaring_sites"]) or "-", e["verdict"]))
    a("")
    return "\n".join(lines)
