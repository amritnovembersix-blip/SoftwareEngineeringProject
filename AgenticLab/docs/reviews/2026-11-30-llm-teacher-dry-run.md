# LLM teacher: 2.00-control, ela9v2-a22

**Simulated teacher answers**, not a person's. Teacher model `claude-sonnet-5-5`, student `c42bac31`, run 2026-11-30 18:13. Synthetic essays only.
The teacher saw the assignment, the essay and each finding, not the AI's confidence or the answer key.
**Nothing was posted** (dry run).

## How good is the teacher? (against the answer key)

- Agreed with **planted** findings: 13/13 (100%) (a good teacher agrees)
- Agreed with **unplanted** findings: 6/6 (100%) (a good teacher does not)
- Stances: agree 19, disagree 0, dismiss 0

Planted means the finding's standard is in the answer key for this submission. An unplanted finding is not always wrong: the writer can produce faults nobody planted.

## What this run does and doesn't show

- **It does not show that the teacher can tell right from wrong.** It agreed with 19 of 19, so this run looks the
  same as a rubber stamp.
- **This student is a weak test.** The essay is full of faults, and a hand read finds the 6 unplanted findings point
  at real ones (lowercase proper nouns, fragments, off-topic lines) under sibling codes of what was planted.
- **Suggested next check:** one student whose findings are mostly unplanted, such as `5660cf80` (16 of 19) or
  `81c4dc30` (20 of 24), about $0.10, before running the class.

## Cost

- This run: 19 findings, 33,752 input + 2,543 output tokens, $0.0929
- Estimate for all 17 students: 174 findings, 309,097 input + 23,289 output tokens, $0.8511

## Findings

| Standard | Condition | AI confidence | LLM stance | Reason | Planted |
|---|---|---|---|---|---|
| 3.L.1.B.f | - | 0.96 | agree | The essay lowercases place names more than once: "united states" in S3, "america" in S4, and also "american" and "south" nearby. The standard asks for capitalized place names, so this is a real, repeated gap worth a quick correction and reminder. | no |
| 4.L.1.A.i | sentences with more than one clause | 0.97 | agree | The essay has repeated fragments and run-ons: "When millions of black people were still held..." (S1), "Because nobody can really defend slavery..." (S2), "While white americans enjoy liberty." and "Which made the situation..." (S3). Comma splices also appear in S1 and S2. This pattern fits 4.L.1.A.i and needs instruction. | no |
| 4.L.1.B.d | - | 0.93 | agree | In S3 the student writes "american freedom" and "white americans" in lowercase. "American" in "american freedom" is a proper adjective and should be capitalized. S2 and S4 also have "america" lowercase, but that is a noun. The error recurs, so it is a real gap under this standard. | no |
| 4.L.1.B.e | - | 0.98 | agree | The essay repeatedly leaves proper nouns lowercase: "frederick douglass," "july," "american," "united states," and "douglass" opening a sentence in S4. S1 also starts a sentence lowercase. This pattern across several paragraphs is a real gap under the capitalization standard, not a one-off slip. | yes |
| 5.L.1.B.h | - | 0.93 | agree | In S4 the student writes "the nations terrible shame" with no apostrophe, though the phrase needs one for the singular possessive ("nation's"). The standard covers exactly this skill, and the essay has no correct possessive to offset the error. It is a single instance, but it fits the standard directly and is worth a short correction. | yes |
| 5.W.1.C.b | - | 0.94 | agree | The essay shows clear, repeated convention errors that editing should have caught: lowercase proper nouns (frederick douglass, july, united states), misspellings (hipocrisy, rethorical, rethoric), and fragments ("When millions...", "While white americans...", "Which made..."). The pattern across S1-S3 is a real gap under editing for conventions. | no |
| 6.W.3.A.b | - | 0.95 | agree | The standard covers precise language, consistent style, and complete sentences. The essay has real fragments ("When millions...", "Because nobody...", "While white americans...", "Which made..."). It also has vague, informal wording ("big speech", "really loud") and off-topic asides about fireworks and history class that break the analytical style. Some of the AI's evidence falls under conventions such as capitalization, but the pattern across paragraphs is real. | yes |
| 6.W.3.A.c | - | 0.95 | agree | The essay has repeated convention errors: uncapitalized proper nouns (frederick douglass, july, united states), fragments ("When millions...", "While white americans enjoy liberty."), comma splices, and misspellings (hipocrisy, rethorical, rethoric). That is a real gap under this standard. The AI's focus on off-topic remarks is more of a focus issue, but the convention evidence is solid. | yes |
| 7.W.2.A.b | - | 0.95 | agree | The essay has real development gaps under this standard. Off-topic asides (plantations in history class, speeches for English class, fireworks in town) and a vague claim about shouting break the link between ideas and evidence. Claims like 'proved his claims' go unexplained, so the support is thin. | no |
| 7.W.2.A.c | - | 0.95 | agree | The essay has real development gaps. Off-topic asides (history class, English class, local fireworks) and an unsupported claim about people not listening to speeches break the link between claims and evidence. Analysis is thin: the 'your' repetition and some quotes are asserted rather than explained. Worth teaching, though the standard's counterclaim element fits this assignment loosely. | no |
| 7.W.3.A.a | - | 0.95 | agree | The standard covers focus and deleting content to clarify meaning. Off-topic lines recur: fireworks in my town (S1), last week's plantation lesson (S2), people not listening unless shouted at (S3), and speeches to read for class (S4). The student didn't cut them in revision. The finding also cites spelling and fragments, which fit conventions better, but the focus problem is real. | yes |
| 7.W.3.A.c | - | 0.95 | agree | The essay shows repeated convention errors: lowercase proper nouns (frederick douglass, july, united states), misspellings (hipocrisy, rethorical, rethoric), and fragments ("When millions...", "Which made..."), plus comma splices. These are real gaps in grammar, spelling, and punctuation. The AI's focus/relevance points belong to other standards, but the convention evidence is enough to agree. | yes |
| 8.W.3.A.a | - | 0.97 | agree | The essay drifts off focus in every paragraph: fireworks in the student's town, last week's class on plantations, a remark about people not listening unless shouted at, and English-class reading in the conclusion. These off-topic lines are exactly what revision should delete under maintaining a clear focus. The spelling and fragment points fit conventions better, but the focus problem is real. | yes |
| 8.W.3.A.b | - | 0.95 | agree | The standard covers precise word choice and syntax suited to a formal analysis. The essay uses vague, informal wording like "big speech," "really loud," and "extremely urgent and sad," plus fragments and run-ons. Some of the AI's evidence fits other standards, but the language problem is real. | yes |
| 8.W.3.A.c | - | 0.96 | agree | The essay has clear convention errors: misspellings (hipocrisy, rethorical, rethoric), lowercase proper nouns (frederick douglass, july, america), and fragments in S1 and S3. These show weak editing. Some AI evidence (off-topic remarks in S2 and S4) is really about focus, but the convention gaps alone justify this standard. | yes |
| 9-10.W.2.A | - | 0.95 | agree | The essay has off-topic digressions (fireworks in town, last week's history class, speeches to read for English) that break its development. The voice is also casual, with lines like "Sometimes people just do not listen to speeches unless you shout." Both are real gaps under 9-10.W.2.A for task, purpose and audience. | yes |
| 9-10.W.3.A.a | - | 0.97 | agree | The essay repeatedly loses focus: S1 inserts local fireworks, S2 a history-class aside, S3 a remark about shouting, and S4 ends on English-class speeches rather than a conclusion drawn from the analysis. This is a real gap in maintaining focus and a conclusion that follows. The AI's spelling and tone points fit conventions better, but the focus findings stand. | yes |
| 9-10.W.3.A.b | - | 0.96 | agree | The standard asks for precise language and syntax choices suited to task, purpose, and audience. The essay relies on vague, informal wording ('big speech,' 'really loud,' 'very powerful') and has fragments. Off-topic asides in S1-S4 show weak revision for audience and task. The AI's spelling point fits conventions better, but the overall style gap is real. | yes |
| 9-10.W.3.A.c | - | 0.96 | agree | The essay has real convention errors: misspellings (hipocrisy, rethorical, rethoric), uncapitalized proper nouns (frederick douglass, july), and several fragments ("When millions...", "While white americans enjoy liberty.", "Which made..."). That fits the standard. Some of the AI's evidence (digressions, informal tone) is about focus and style, not conventions, but the core gap is real. | yes |
