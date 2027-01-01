# AI-assistance disclosure

Use this text in the manuscript's Acknowledgments (already included in `paper/paper.tex`) and in any submission-system field that asks about AI-generated content.

## Statement

I used AI assistants (Kiro and the language models it selected; the model for each session was chosen automatically and I did not record it) as follows.

- Code. They wrote or edited most of the simulator, the test suite, the analysis scripts and the figure code.
- Method and experiments (previous revision). An assistant proposed the RDB design from the factorial results, implemented it and its tests, ran the tuning, the held-out evaluation and the measured Blender renders, and drafted the new sections.
- Method and experiments (this revision). At my request, an assistant implemented the starvation guard, the hard budget with three admission rules, the MATCH baseline and the calibrated timing model with their tests, wrote the preregistration file, ran the tuning, the second held-out block (seeds 20000-20099) and the 108 validation renders, and drafted the section on them.
- Text. They drafted and edited text in all sections of the manuscript, including the abstract, related work, results and limits.
- References. They helped look up and format references.

I specified the study design and parameters of the earlier revision, set the requirement for a separate tuning split and held-out seeds, checked the numbers in the text against the generated tables, verified each reference record against Crossref or the source page, reviewed the manuscript, and am responsible for its content. The assistants are not authors. No human subjects or personal data were involved.

## Notes for the owner

- This is stated by section and by task, because IEEE asks for AI-generated content to be disclosed in the acknowledgments with the system used and the parts affected. I did not confirm the current wording of the IEEE policy this session (the policy page did not load). Re-read it on the day you submit.
- The method bullet and the sentence "I ... reviewed the manuscript" were written by the assistant for this revision. Read the new sections and confirm both before submitting; change the wording if your own role differed.
- If you can recover the exact model names from your Kiro session history, add them. The text above says they were not recorded, which is accurate for this revision.
- The reference verification log (`docs/references_verification.md`) says for several references that only the bibliographic record was checked, not the full text. The manuscript says the same.
