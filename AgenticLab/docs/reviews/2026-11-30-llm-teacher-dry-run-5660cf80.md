# LLM teacher: 2.00-control, ela9v2-a22

**Simulated teacher answers**, not a person's. Teacher model `claude-sonnet-5-5`, student `5660cf80`, run 2026-11-30 18:25. Synthetic essays only.
The teacher saw the assignment, the essay and each finding, not the AI's confidence or the answer key.
**Nothing was posted** (dry run).

## How good is the teacher? (against the answer key)

- Agreed with **planted** findings: 3/3 (100%) (a good teacher agrees)
- Agreed with **unplanted** findings: 15/16 (94%) (a good teacher does not)
- Stances: agree 18, disagree 0, dismiss 1

Planted means the finding's standard is in the answer key for this submission. An unplanted finding is not always wrong: the writer can produce faults nobody planted.

## Hand check

- **One dismissal:** `3.W.1.B.a`, which was also the lowest AI confidence (0.54). One case, so not evidence of calibration.
- **The unplanted agrees mostly point at real faults.** The essay has two verb slips ("speaked", "choosed"), two
  off-topic central-idea sentences and thin analysis. The unplanted findings repeat these under neighbouring
  standards, so code-level "unplanted" overstates how many findings are wrong.
- **It is still lenient.** It often says part of the AI's evidence belongs elsewhere, or that errors are minor, and
  agrees anyway. Across both students: 37 agree, 1 dismiss, 0 disagree.
- **Confidence barely varies on this assignment:** of 174 findings, 165 are High, 2 Medium and 7 Low, so a
  calibration chart by confidence level has little to compare, whoever answers.

## Cost

- This run: 19 findings, 38,713 input + 2,451 output tokens, $0.1019
- Estimate for all 17 students: 174 findings, 354,530 input + 22,446 output tokens, $0.9335

## Findings

| Standard | Condition | AI confidence | LLM stance | Reason | Planted |
|---|---|---|---|---|---|
| 3.W.1.B.a | - | 0.54 | dismiss | The essay is all declarative, but the standard's mention of imperative and exclamatory sentences does not fit a formal rhetorical analysis, where those types would be out of place. S1's real flaw is an off-target central idea, which falls under main idea or focus, not sentence variety. | no |
| 5.L.1.A.d | verb tenses across a passage | 0.96 | agree | The essay shows the same verb-form error twice: "speaked" in S1 and "choosed" in S3. Both are irregular past tense forms built incorrectly, which falls under using and correcting verb tenses. Two instances show a pattern that merits a short mini-lesson. | no |
| 5.W.1.C.b | - | 0.86 | agree | S3 has the nonstandard past tense "choosed" (should be "chose"). The essay repeats this kind of slip with "speaked" in S1, so it is a pattern of irregular-verb errors that editing should catch. The standard covers editing for conventions, so it fits, though the finding understates the pattern. | no |
| 6.W.3.A.a | a full essay or multi-paragraph piece | 0.95 | agree | The essay breaks focus in two places that the standard covers. S1 says the central idea is that Douglass traveled to an event to talk about history, which doesn't match the stated purpose. S4 adds an unrelated theme about thunder and storms, so the conclusion doesn't follow from the text. The verb slips ("speaked," "choosed") are minor, but the off-topic sentences show a real revision gap. | no |
| 6.W.3.A.c | a full essay or multi-paragraph piece | 0.96 | agree | The essay has real revision and editing gaps: "speaked" and "choosed" are nonstandard verb forms, and the unrelated claims about Douglass traveling to talk about history and about thunder and storms show the student did not reread for purpose and focus. The S4 point is more about focus than conventions, but it still shows weak revision. | no |
| 7.W.2.A.b | - | 0.94 | agree | The essay shows this gap. In S2 the quotations are mostly restated or labeled ('This shows that slavery is bad') instead of tied to the claim through analysis. S4 also adds an irrelevant claim about thunder and storms, which undermines relevant details. This fits the standard's call for relevant details and clear links between ideas and evidence. | no |
| 7.W.3.A.a | a full essay or multi-paragraph piece | 0.96 | agree | The essay shows a real revision gap under this standard. S1 states a central idea about Douglass traveling to an event that contradicts the stated purpose. S4 adds a claim about thunder and storms that does not follow from the analysis. Both are off-focus content that needed to be deleted. The verb errors (speaked, choosed) are convention slips, but the focus problems justify the finding. | no |
| 7.W.3.A.c | a full essay or multi-paragraph piece | 0.96 | agree | The essay shows real gaps in revising and editing. Irregular past-tense errors ("speaked," "choosed") break standard usage, and S1 and S4 contain off-topic sentences about "the central idea" and thunder that a careful revision would have removed. The S4 sentence is more a revision slip than a usage error, but together the pattern is worth addressing. | no |
| 8.RI.1.A | - | 0.93 | agree | S4 claims a second main theme about thunder and storms during summer speeches, with no textual support and no basis in the speech. The same unsupported move appears in S1's central idea about Douglass traveling to an event. This is a real gap in drawing conclusions from the text. | yes |
| 8.RI.1.D | - | 0.96 | agree | The essay really does misstate central idea in S1 (Douglass "traveled to an event" to talk about history, which is only a surface event) and S4 ("thunder and storms" theme is invented and irrelevant). These undercut an objective summary and main-idea explanation, though the purpose statement is sound. | no |
| 8.RI.2.C | - | 0.90 | agree | The essay names devices but rarely analyzes diction or syntax. In S2 the quoted "blasphemy" line is just restated as "slavery is bad," with no look at the word's religious force. In S3 "sham" and "unholy license" are only defined, and the "harsh repetition" is never quoted or examined. Word choice and tone go unanalyzed, so the gap under this standard is real. | no |
| 8.W.3.A.a | a full essay or multi-paragraph piece | 0.96 | agree | The essay has real focus breaks: S1 gives a 'central idea' that Douglass traveled to an event, and S4's conclusion adds a 'theme' about thunder and storms. These are off-topic and undercut the conclusion, which fits this standard's focus and revision wording. The misspellings are minor conventions, but the focus lapses justify the finding. | no |
| 8.W.3.A.c | a full essay or multi-paragraph piece | 0.95 | agree | The essay shows nonstandard verb forms ("speaked," "choosed") that are real conventions errors. The off-topic sentences about the "central idea" in S1 and "thunder and storms" in S4 show the writer did not revise or edit for task and purpose. The pattern justifies attention under this standard. | no |
| 9-10.RI.1.A | inferences from a passage | 0.92 | agree | In S2 the student follows quotes with restatement ("This shows that slavery is bad"; "he is asking if he has to argue"). In S3 the sham/unholy license quote is simply paraphrased as "totally fake," and the repetition claim has no quote at all. This is a real gap in drawing inferences and citing thorough evidence. | yes |
| 9-10.RI.1.D | - | 0.97 | agree | The essay really does misidentify central ideas under RI.1.D. In S1 the central idea is given as Douglass traveling to an event to talk about history, which is a trivial detail. In S4 the "other main theme" is thunder and storms, which has nothing to do with the speech. The sound central idea about hypocrisy is stated elsewhere, but the student does not develop two ideas or explain their significance. | yes |
| 9-10.RI.2.C | - | 0.91 | agree | In S3 the student quotes "sham" and "unholy license" but only paraphrases them as 'fake.' There is no analysis of the tone (scorn, indignation) or of how the diction and the parallel syntax build up across the passage. The repetition is mentioned but never quoted or examined. This is a real gap under the standard. | no |
| 9-10.W.2.A | - | 0.95 | agree | The conclusion includes a sentence claiming the main theme is thunder and storms during summer speeches, which has nothing to do with the analysis and breaks coherence. S1 has a similar off-topic claim about travel, so it is a real pattern. It is a clear gap in coherent writing for the task and purpose. | no |
| 9-10.W.3.A.a | a full essay or multi-paragraph piece | 0.96 | agree | The essay loses focus and fails to review and revise: S1 says the central idea is that Douglass traveled to an event, and S4 calls thunder and storms a main theme. Both are unrelated to the analysis, so the conclusion does not follow from the text. The misspellings (speaked, choosed) are minor, but the off-topic claims are a real focus and revision gap. | no |
| 9-10.W.3.A.c | a full essay or multi-paragraph piece | 0.96 | agree | The essay has real revision and editing gaps. "speaked" (S1) and "choosed" (S3) are nonstandard past-tense verb forms that a proofread would catch. S1 and S4 also contain off-topic sentences (Douglass "traveled to an event"; "thunder and storms") that show the student did not review for task and purpose. The S4 one fits the standard's wording on revision; the verb errors fit its conventions wording. | no |
