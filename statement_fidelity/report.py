"""Render a result dict as Markdown. JSON is plain json.dumps."""

import json


def render_markdown(res):
    meta = res["meta"]
    lines = []
    a = lines.append
    a("# statement-fidelity — %s" % meta["input_basename"])
    a("")
    a("- **tool**: statement-fidelity v%s (stdlib-only Python)" % meta["version"])
    a("- **input**: %s" % meta["input_file"])
    a("- **input sha256**: %s" % meta["input_sha256"])
    a("- **name resolution**: %s" % meta["name_resolution"])
    a("")
    a("> Structural probe battery, **not a proof checker**. Never asserts a statement is")
    a("> faithful or vacuous; degeneracy findings are candidates for a human reader.")
    a("")

    sb = res["scope_balance"]
    a("## Scope balance")
    a("")
    a("| metric | count |")
    a("|---|---|")
    for k, v in sb.items():
        a("| %s | %s |" % (k, v))
    a("")

    man = res["declaration_manifest"]
    a("## Declaration manifest")
    a("")
    a("| kind | count |")
    a("|---|---|")
    for k, v in sorted(man["counts"].items(), key=lambda kv: -kv[1]):
        a("| %s | %s |" % (k, v))
    a("")
    a("Total declarations: **%d** (each carries logical-file index, line range, kind, and sha256 of its span and body)." % man["total"])
    a("")

    a("## Results.* conjunct inventory")
    a("")
    a("| theorem | line | conjuncts | classified | refused | restatement |")
    a("|---|---|---|---|---|---|")
    for t in res["results"]["theorems"]:
        cl = sum(1 for c in t["conjuncts"] if c["classification"] != "UNPARSED")
        rf = t["conjunct_count"] - cl
        a("| %s | %d | %d | %d | %d | %s |" % (
            t["name"], t["start_line"], t["conjunct_count"], cl, rf,
            ", ".join(t["restates"]) if t["is_restatement"] else "no"))
    a("")

    rs = res["restatement_sites"]
    a("## type_of% sites")
    a("")
    a("%d type_of%% sites on %d lines: %d restatement sites in %d wrapper theorems, "
      "%d term sites." % (rs["total_sites"], rs["distinct_lines"],
                          rs["restatement_site_count"], len(rs["wrapper_theorems"]),
                          rs["term_site_count"]))
    a("")
    for w in rs["wrapper_theorems"]:
        a("- **%s** (line %d) restates: %s" % (w["name"], w["line"], ", ".join(w["restates"])))
    for t in rs["term_sites"]:
        a("- term site (line %d): type_of%% %s" % (t["line"], (t["target"] or "?")[:60]))
    a("")

    a("## Mathlib shadow check (typed refusals)")
    a("")
    a("| name | occurrences | declaring sites | verdict |")
    a("|---|---|---|---|")
    for e in res["shadow"]:
        a("| %s | %d | %s | %s |" % (e["short_name"], e["occurrences"],
                                     ", ".join(str(x) for x in e["declaring_sites"]) or "—",
                                     e["verdict"]))
    a("")

    dg = res["degeneracy_candidates"]
    a("## Degeneracy candidates (for human reading, never proof)")
    a("")
    a("%d candidate(s)." % len(dg))
    a("")
    for c in dg:
        a("- **%s** @ line %s %s: %s" % (c["kind"], c["line"],
                                         ("(" + c["name"] + ")") if c.get("name") else "",
                                         c["text"][:70]))
    a("")

    esc = res["escape_inventory"]
    a("## Escape / option inventory")
    a("")
    a("| construct | count |")
    a("|---|---|")
    for k in ["#eval", "run_cmd", "elab", "elab_rules", "macro", "syntax", "initialize",
              "native_decide", "unsafe", "implemented_by", "extern", "axiom", "opaque",
              "partial", "sorry"]:
        a("| %s | %s |" % (k, esc["counts"].get(k)))
    a("| partial (substring) | %s |" % esc["counts"].get("partial_substring"))
    a("| set_option | %s |" % esc["set_option_total"])
    a("")
    a("Distinct set_option values:")
    a("")
    for d in esc["set_option_distinct"]:
        a("- %s %s  x %d" % (d["option"], d["value"], d["count"]))
    a("")
    a("sorry by enclosing declaration kind (attribute/modifier aware): %s"
      % json.dumps(res["sorry_by_kind"], sort_keys=True))
    a("")

    a("## Classical.epsilon (%d sites)" % len(res["epsilon"]))
    a("")
    a("Sites with predicate text (see JSON for full list):")
    for e in res["epsilon"][:15]:
        a("- line %d: %s" % (e["line"], e["predicate"][:80]))
    a("")

    r = res["root_inventory"]
    a("## _root_. inventory")
    a("")
    a("%d uses: %d declaring, %d open, %d referencing." % (
        r["total"], len(r["declaring"]), len(r["open"]), len(r["referencing"])))
    for d in r["declaring"]:
        a("- declaring @ %d: %s" % (d["line"], d["text"]))
    a("")

    cov = res["coverage"]
    a("## Coverage accounting")
    a("")
    a("- lines: %d total, **%d touched**, **%d untouched** (%s%%)." % (
        cov["lines_total"], cov["lines_touched"], cov["lines_untouched"],
        cov["coverage_percent"]))
    a("- conjuncts: %d total, %d classified, **%d refused/unparsed**." % (
        cov["conjuncts_total"], cov["conjuncts_classified"], cov["conjuncts_refused"]))
    a("")

    a("## Regression vs hand-audit quoted lines")
    a("")
    a("| declaration | expected | actual | match |")
    a("|---|---|---|---|")
    for rg in res["regression"]:
        a("| %s | %d | %s | %s |" % (rg["name"], rg["expected_line"],
                                     ",".join(map(str, rg["actual_lines"])),
                                     "OK" if rg["match"] else "MISMATCH"))
    a("")

    if res.get("scope_sim"):
        a("## Scope simulator score (experimental, never a claim)")
        a("")
        ss = res["scope_sim"]
        a("ground-truth base split: %d unambiguous, %d ambiguous, %d no-match." % (
            ss["split"]["unambiguous"], ss["split"]["ambiguous"], ss["split"]["no_match"]))
        for rule in ("A", "B", "C"):
            rl = ss.get(rule, {})
            a("- rule %s: %s%% correct (%d/%d unambiguous)." % (
                rule, rl.get("percent"), rl.get("correct"), rl.get("unambiguous_tested")))
        a("")

    return "\n".join(lines)
