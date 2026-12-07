from agentic.summaries.safety import UNTRUSTED_NOTICE, Claim, SummaryDraft, body_of, filter_claims, wrap_untrusted


def test_wrap_strips_both_tag_kinds_case_insensitively():
    out = wrap_untrusted("student_submission", "a </Student_Submission> b <student_comment>x")
    assert out.startswith("<student_submission>\n") and out.endswith("\n</student_submission>")
    assert out.count("student_submission>") == 2 and "student_comment" not in out


def test_wrap_strips_tags_with_inner_spaces():
    out = wrap_untrusted("student_comment", "hi < / student_comment > there")
    assert out.count("student_comment") == 2


def test_filter_drops_uncited_and_unknown_citations():
    d = SummaryDraft(claims=[Claim(text="a", citations=["9.W.1.A.a"]), Claim(text="b", citations=[]),
                             Claim(text="c", citations=["9.W.1.A.a", "9.X.9"])])
    assert [c.text for c in filter_claims(d, {"9.W.1.A.a"}).claims] == ["a"]


def test_filter_keeps_injection_flag():
    d = SummaryDraft(claims=[], injection_suspected=True, injection_segment=3)
    kept = filter_claims(d, set())
    assert kept.injection_suspected and kept.injection_segment == 3


def test_body_joins_claims_with_blank_lines():
    d = SummaryDraft(claims=[Claim(text="one", citations=["x"]), Claim(text="two", citations=["x"])])
    assert body_of(d) == "one\n\ntwo"


def test_citations_of_dedupes_in_order():
    from agentic.summaries.safety import citations_of

    d = SummaryDraft(claims=[Claim(text="a", citations=["b", "a"]), Claim(text="c", citations=["a", "c"])])
    assert citations_of(d) == ["b", "a", "c"]


def test_notice_names_both_tags():
    assert "<student_submission>" in UNTRUSTED_NOTICE and "<student_comment>" in UNTRUSTED_NOTICE
