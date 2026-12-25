# PaperGrader work log

This is a day-by-day account of the work covered in our conversation and the files currently in this project. It includes what I built, what you ran or reviewed, the problems we found, and what remains unfinished. Dates are based on the saved files, backup folders, and Git history. They are the best available record, but file dates are not a complete record of every action. Where I cannot verify that something happened, I say so.

The project is in `C:\Users\User\Documents\AUB-Projects\PaperGrader`. The starting point was your PaperGrader project proposal and your request to gather the papers and grades, prepare the data, and begin implementing the project. Instructions quoted or found inside the proposal were treated as project material; your messages determined the work to carry out.

## 20 October 2026

The first stage was gathering the paper records and human grades for the 2026 cycle. The original grades backup has a 20 October file date. The account below also uses the export results recorded earlier in our conversation.

The database was queried without changing production records. An early count reported 843 submitted papers, 819 with PDFs, 2,089 grade rows across 739 papers, and 72 graders. Later export reports used a filtered working set. These were counts at different stages, so they should not be treated as one final dataset.

The rubric was mapped to five criteria: introduction out of 15, national out of 20, international out of 20, resolutions out of 40, and format out of 5. Some committees could override these maximums. The International Criminal Court used 15, 25, 35, 20, and 5 instead. The checks were set up to account for those differences rather than treating every score as if the same maximum applied everywhere.

Two main tables were prepared. The grades table had one row for each grade, with a paper ID, committee, topic, grader ID, five criterion scores, and a total. The papers table had one row for each paper, its committee, its file location, and its number of grades. The total was the sum of the five criterion scores before any coordinator penalty.

Names were replaced with paper IDs such as `P0001` and grader IDs such as `G001`. The IDs were assigned in random order so their numbering would not reveal a committee or school. The key linking those IDs to real people was kept outside the repository, under `C:\Users\User\Documents\BEYMUN\pp_analysis_key\`. The project was not supposed to contain that key.

The export excluded the committee identified as testing or demo data. The earlier export report described 25 papers from "Fake Committee - Testing" being left out. The working export at that stage contained 820 papers and 2,014 grade rows, with 69 graders. Of those papers, 714 had at least one grade. These were earlier working counts, not the final 692-paper selection used later.

The first checks compared the two tables and looked for papers without grades, grades pointing to an unknown paper, inconsistent grader identities, and scores outside the allowed rubric range. The report found 106 submitted papers with no grades, 20 all-zero grade rows, three out-of-range format scores, and one graded paper without a PDF path. These findings applied to the larger early export. They should not be confused with the smaller set of problems remaining after later filtering.

The number of grades per paper was also uneven. The early report showed 543 papers with three grades, 142 with two, 24 with four, and five with one. That mattered because a paper with one human grade provides a different kind of reference from a paper with several grades.

Grader accounts were identified by numeric account IDs, so ordinary differences in name spelling did not create different grader IDs. The earlier export checks also reported no duplicate person accounts based on matching names or emails. This did not mean graders agreed with one another; it only meant that the identity checks did not find that particular problem.

The first export did not download the actual paper files. It contained their storage locations. I pointed out that these locations could still reveal information about a delegate, even when the name columns had been removed. A table with anonymous-looking IDs is not fully anonymous if its file paths or document text still contain identifying information.

The early export was described as living in an ignored `data-eng/` folder. You then asked to keep the working CSV files in the current project's `/data` folder. The active tables are now `data/grades.csv` and `data/papers.csv`.

## 21 October 2026

The project was set up as a local Python project. I created the preparation code, dependency files, tests, and instructions for running it. The first Git commit was recorded on 21 October with the message `Initialize PaperGrader data preparation pipeline`.

You encountered an error when trying to activate `.venv\Scripts\Activate.ps1`. The local Python environment was subsequently made usable, and the required packages were installed. The project can run directly with `.\.venv\Scripts\python.exe`, which avoids relying on whether the environment is currently activated in PowerShell.

The dependencies were split into files according to what they are used for. `requirements.txt` contains the main dependencies. `requirements-analysis.txt` adds the packages used by the grade analysis notebook. `requirements-text.txt` adds the packages used for PDF rendering and reading scanned pages. This makes it possible to install the tools needed for a particular task without hiding the setup in a notebook or an unrecorded command.

Git was initialized and configured for the project. You clarified that `kofdarc` is an organization and that the signed-in user owns it. The local repository now points to `https://github.com/kofdarc/PaperGrader.git`. You also asked to remove the repository under the personal account. The local files confirm the organization remote and the initial commit, but they do not prove that the personal repository was deleted. I cannot mark that deletion as verified from the available local record. The current project also contains work beyond the initial commit; the local changes should not all be assumed to have been pushed to GitHub.

Private data, generated outputs, the Python environment, and local secrets were excluded from Git through `.gitignore`. The main ignored folders are `data/`, `artifacts/`, and `.venv/`. The private identity key remained outside the project. The original storage paths in the paper table still require care because they can identify people.

I implemented grade preparation in `papergrader.py`. It reads the working tables, checks scores against the appropriate rubric, and produces a separate set of scores for later research. It checks for invalid numbers, scores outside the allowed range, totals that do not match the criterion scores, unknown paper IDs, and repeated grades from the same grader for the same paper.

The preparation also estimates whether a grader tends to give higher or lower scores than the other graders working on overlapping papers within the same committee. It adjusts the paper estimates using those differences. This is an attempt to reduce differences caused by grading habits; it is not proof that any particular grader is objectively too strict or too generous.

Each criterion is handled separately. The code checks whether the pattern of shared papers gives enough connections between graders to compare their results. If two groups of graders have no shared papers connecting them, the code flags that problem rather than pretending their grading differences have been measured on the same basis.

Paper estimates based on fewer grades are pulled somewhat toward the surrounding average. The default uses the number of retained grades divided by that number plus one. For example, three retained grades give a weight of three quarters. This is a simple starting rule, not a measured confidence score. The adjusted scores are saved separately and are not forced back inside the rubric limits.

The preparation outputs are in `artifacts/prepared/`: `labels.csv` contains the paper scores to use as provisional learning targets, `grader_offsets.csv` contains the estimated grader differences, `issues.csv` records excluded or questionable grade rows, and `summary.json` records the counts and settings. The original human grades remain available in `data/grades.csv`; the preparation step does not replace them with adjusted values.

I built `download_papers.py` to select and download only the papers needed for this project. The selection required at least two usable grades and a path to the requested file format. At the download stage, this selected 700 papers. The downloader writes a list of selected papers, a result for each attempted download, and checks of the files it saved.

The first PDF download attempts returned HTTP 401 errors for several papers. I changed the download approach to use Cloudflare R2's S3-compatible access method with an Access Key ID and Secret Access Key. A Cloudflare API token and an R2 file-access key are not interchangeable in that download flow. The downloader was changed to stop after an authentication failure so it would not keep making hundreds of requests with credentials that were not working.

The downloader saves files under their paper IDs, checks whether an existing file is already usable, and can resume without downloading every successful file again. PDF checks include confirming that the content is a PDF and that the PDF reader can open its page structure. Word checks examine the contents of a DOCX package, rather than trusting a `.docx` filename. Older `.doc` files receive a basic file-type check before later conversion.

The authorized private-bucket checks focused on the selected files, not unrelated objects in the bucket. The PDF download report showed 698 successful PDFs out of 700 selected papers. P0326 pointed to an empty object. P0272 pointed to HTML content even though the object was supposed to be a PDF. The error messages were made more useful by distinguishing an empty object from HTML saved under a PDF name. No cloud objects were changed or deleted.

You suggested using the Word files for text extraction. I connected to Render using the AUBMUN workspace you approved and made a read-only lookup against the existing database. The lookup was restricted to the already mapped paper records for 2026. It did not add unrelated delegates or change production data.

The Word-path export was matched back to the existing paper IDs. Every mapped paper matched once, and the PDF paths were checked against the existing table before adding `word_path`. At that stage, the papers table had 820 rows and 819 nonempty Word paths. The older table was backed up in `artifacts/papers-before-word.csv`, and an audit was saved in `artifacts/word-export-audit.md`.

The actual Word download was run from your authenticated terminal. The agent shell did not inherit the R2 keys from that terminal. Your reported result was 694 verified Word files and six failures. P0655, P0002, P0796, and P0282 failed the DOCX package checks. P0791 and P0208 were empty objects. The six Word failures were separate from the two PDF failures.

We first reduced the working tables to the 700 selected papers that had at least one verified local file. That left six papers with only a PDF and two with only a Word file. You then asked to remove the papers with only one format, keeping a final count of 692. Those eight papers and their 21 grade rows were removed from the active tables. Earlier tables and excluded local files were archived under `artifacts/backups/`. The cloud submissions were not deleted.

The final active selection became 692 papers, 1,965 raw grade rows, 24 committees, and 69 graders. Each selected paper has both a local PDF and a local Word file. There are 692 PDFs and 692 Word files; the Word files consist of 690 DOCX files and two older DOC files. The active paper table has `paper_id`, `committee`, `file_path`, `word_path`, and `n_grades`. The active grades table has `paper_id`, `committee`, `topic`, `grader_id`, `crit1_intro`, `crit2_national`, `crit3_international`, `crit4_resolutions`, `crit5_format`, and `total`.

After preparation on this final selection, two grade rows were outside the rubric range and two other rows were all zero. The default analysis leaves these four rows out, giving 1,961 retained grades across the same 692 papers. All-zero grades are treated as possibly unfinished, not automatically proven mistakes. The preparation can keep them for comparison. The raw table continues to contain all 1,965 rows.

I created `notebooks/PaperGrader_grade_analytics.ipynb` so the grades could be explored in Google Colab or locally. It needs the grades CSV, not the private paper text, the identity key, or storage credentials. I also created `scripts/build_grade_notebook.py` to rebuild the notebook and `scripts/verify_grade_notebook.py` to check that it executes.

The notebook checks the data before drawing conclusions. It shows the number of grades per paper, the amount of work assigned to each grader, score distributions, the use of each rubric criterion, and differences between committees. Scores for criteria with different maximums are put on comparable fractions when that comparison is appropriate. It also shows how the results change when all-zero rows are kept or excluded.

The notebook examines how much graders disagree on the same paper. It compares each grade with the average of the other graders for that paper, so the grade being checked is not included in its own comparison average. It reports both differences in points and whether graders rank papers similarly. These answer different questions: two graders can rank papers similarly while consistently giving different numbers of points.

It flags papers whose highest and lowest total scores differ by at least 20 points. There were 196 papers meeting that threshold in the final analysis. This is a list for inspection, not a rule for deleting those papers. The notebook also repeatedly resamples committees to show how much some average results can change depending on which committees are included.

The notebook was executed, and its tables were saved under `artifacts/analytics/`. Those include coverage, grader workload, paper summaries, criterion summaries, disagreement lists, committee comparisons, and checks of how choices such as excluding zero rows affect the results. These are descriptions of the human grades. They are not model performance results, and they do not establish that a grader caused a particular difference.

I then built the paper-text preparation in `text_pipeline.py`. It prefers usable Word text and uses PDF text when the Word extraction is not usable. For DOCX files, it reads paragraphs and tables in document order, keeps footnotes, and leaves out document properties, headers, footers, and deleted tracked changes. Leaving out those parts reduces unnecessary personal information, but does not guarantee that every name or identifier has been removed.

The two older DOC files, P0175 and P0323, were converted locally with LibreOffice before extraction. P0550 did not provide usable ordinary text and needed OCR, meaning text recognition from the page images. The OCR ran locally using RapidOCR and ONNX Runtime. Paper text was not sent to an external AI service. Before manual corrections, the resulting dataset used DOCX text for 689 papers, converted DOC text for two, and OCR text for one.

The text cleanup used the external private key to remove known delegate names. It also removed matching email addresses, isolated eight-digit identifiers, some phone-number patterns, and labeled personal or school information. Country names and substantive references in the papers were not meant to be removed merely because they looked like names. Unknown personal details can still remain, so human privacy review was kept as a required step.

The extraction checks looked for empty or unusually short text, unusually long text, broken characters, missing sections, and large differences between the Word and PDF versions. All 692 papers ended up with some text. There were no exact duplicate text matches at that stage. Four papers were flagged for Word/PDF differences, and one was flagged for a broken character. P0550 still needed a close OCR check because a successful recognition run does not mean the words and spaces are correct.

The text and score outputs were joined in `artifacts/dataset/dataset.csv` and `artifacts/dataset/candidates.jsonl`. The CSV is a flat table. The JSONL file stores one paper per line and can keep its sections and other details together. `manifest.csv` records the extraction source, file checks, and quality flags. Separate text files were also saved for easier inspection.

You clarified that the body of each paper follows introduction, national, international, and resolutions, in that order. I implemented that order in `sectioning.py`. For papers with four substantive body paragraphs, the paragraphs map directly to the four sections. For longer papers, the code uses the order, wording, and any clear headings to choose boundaries. It does not simply cut each paper into four equal pieces.

You also clarified that sources come afterward, should have a clear label, use MLA formatting, and can be left out of the model's input. I separated sources from the body using labels such as Sources, References, Bibliography, and Works Cited. Where a clear label was missing, the code could use a final run of MLA-like citations as a fallback and flag that decision for review. Citation formatting is only a clue; it is not proof that the boundary is correct or that the references follow MLA correctly.

The full redacted extraction was kept in `text`, while `model_text` was created for the substantive body without the detected sources and header material. The source list is retained separately rather than deleted. This allows later checking of where the body ends and the references begin.

At the end of that stage, all 692 papers had four nonempty provisional body sections. There were 630 papers mapped using the four-paragraph structure and 62 split using wording and order. Sources were found using a heading in 634 papers and a citation-pattern fallback in 44. Fourteen papers had no reliable sources cutoff. Thirty-nine papers had close alternative section splits, and five needed a fallback based on sentences because paragraph boundaries were not clear.

I saved `section_qa.csv` to list the checks and flags, and `section_boundaries.csv` to record the chosen positions. I also wrote `scripts/check_section_sample.py` and checked a sample of 12 papers against Word/XML structure. Those checks passed, but they checked structure, not whether a human reader would agree with every section assignment.

Review decisions were tied to fingerprints of the text and section contents. A fingerprint is a value calculated from the contents, so a change can be detected later. The purpose was to keep an approval attached to the version that had actually been checked. The separate `training_ready.jsonl` file initially contained no papers because human review had not yet been recorded. "Text extracted successfully" and "ready for model training" were deliberately kept separate.

## 24 October 2026

You asked for a better way to review the extracted data than opening `dataset.csv` and `section_qa.csv`. I built a local browser reviewer using `review_app.py` and the files in `review_ui/`: `index.html`, `style.css`, and `app.js`. The reviewer runs on this computer at `http://127.0.0.1:8766`. It does not upload the papers or expose the service to other computers through the normal launch command.

The main view places the original PDF beside the extracted sections. It has a paper list, paper-ID and committee search, issue filters, previous and next controls, a PDF page selector, an enlarge control, and a link to the original Word file. The body sections and sources have separate tabs. A small strip shows their relative word counts. Human grades are not shown in this review screen, so they do not influence the text and boundary checks.

I added instructions beside the section text. For the introduction, the check is whether it explains the issue and stops before the country's position or actions. For national, the check is the country's stance and domestic policies or actions. For international, it is past international work, UN activity, treaties, and cooperation. For resolutions, it is the proposed actions, including the final proposal sentence. For sources, it is the start of the actual bibliography after the label, without accidentally removing a final proposal paragraph.

The reviewer adds more specific instructions when a paper has a flag. An uncertain split asks the reviewer to compare the sentences on each side of the boundary. A guessed sources cutoff asks for comparison with the first real reference. A Word/PDF difference asks the reviewer to compare both versions and decide which contains the intended text. OCR asks for checks of missing lines, spacing, words, numbers, punctuation, and page breaks. Privacy instructions ask for remaining delegate names, IDs, school details, emails, and phone numbers in the extracted model text. The original PDF can still contain those details.

I added a section-transition view and a view of the full redacted extraction. This lets the reviewer inspect where one section ends and the next starts instead of having to find the same positions in a large CSV cell. Papers can be filtered to focus on uncertain boundaries, unclear sources, extraction problems, pending reviews, or completed reviews.

Review approval was split into three checks: identifying details removed from model text, sections and sources cutoff matching the original, and complete readable text. Notes could be saved without approving a paper. Saving writes to `artifacts/dataset/review_decisions.csv`, refreshes the dataset, and updates the training-ready subset. No real papers were approved by the automated UI tests.

The review server also checks that save requests come from the local reviewer and rejects saves based on an older text or section version. It restricts which paper files can be opened through the web interface. The browser code inserts document text as text, so a paper's contents are not treated as executable page code. These checks support a local review tool; the tool was not built or deployed as a public multi-user service.

The layout was checked in local Chrome at desktop, tablet, and phone widths. On a narrow phone screen, the PDF and section text are shown one at a time, with a switch between them, and the paper list opens separately. I tested the search, filters, section tabs, PDF paging, empty search result, and mobile controls. The in-app browser was unavailable, so browser tests used local Chrome through Playwright. A separate design-inspection tool timed out; I did not count that tool as a successful check. Screenshots and working browser interactions were checked directly instead.

I added `REVIEW_GUIDE.md` with concrete instructions for reviewing each section and each approval box. I also added startup instructions to `README.md`. The original viewer passed its UI checks, and the Python test suite reached 26 passing tests at that stage.

You then identified P0550 as needing OCR correction and asked to edit directly in the reviewer. You also asked to avoid repeating completed reviews and to make the labels clearer. I added an editing mode to every section tab, including sources. The **Edit section text** button opens a text box beside the PDF. The reviewer can fix wording and spacing, or cut a misplaced paragraph from one tab and paste it into another. **Preview section** switches back to reading the draft.

The edits are stored separately from the raw PDF and Word files. Saved corrections go into `artifacts/dataset/manual_corrections.json`. Previous correction information, text, and review state are recorded in `review_history.jsonl`. The original submissions are not overwritten. Saving updates the dataset CSV, paper records, text files, model input, review state, and related checks using the corrected sections.

An edited paper uses the explicit sections saved by the reviewer instead of being automatically split again. This is important because correcting a boundary would be pointless if the next extraction run immediately guessed a different boundary. Sources remain separate from the body and are excluded from the model input.

Saved corrections are tied to the original PDF and Word file contents. If the source files stay the same, a later extraction run reapplies the saved corrections and keeps the matching approvals. If a source file changes, the old correction is flagged rather than silently approving the new source. Editing one paper does not clear the approvals on the other papers.

Editing clears the three approval boxes for that paper's changed text. After checking the final corrected version, the reviewer can tick the boxes and save the edits and approvals together. This means there is no separate requirement to save a correction, return later, and review that same saved correction again. The approval belongs to the final contents that were saved.

I added **Save & next pending**. It saves the current work and opens another unfinished paper. Completed papers are excluded from the pending and issue queues, while remaining available in the all-papers and reviewed views. If the current issue queue has no other unfinished paper, the control can continue into the broader pending list.

I also added draft recovery in the same browser. Unfinished section edits, notes, and review checks are stored locally as a draft. Reloading or leaving and returning to a paper can restore that draft if it still matches the saved paper version. The reviewer also remembers the last unfinished paper. A browser draft is not the same as saving to the project files: **Save** is still needed to apply the correction to the dataset. Clearing browser storage or using a different browser can lose an unsaved browser draft.

The labels were made larger and easier to distinguish. The body tabs are now numbered **1. Introduction**, **2. National**, **3. International**, and **4. Resolutions**, with a separate **Sources** tab. The selected tab has a stronger visible state. The section heading, issue labels, review labels, and editing controls were made clearer. The sources editor explicitly says that its contents are excluded from model input. The page also shows whether a paper is pending, saved with a correction, or already reviewed.

I tested the full editing flow on a temporary copy of the data: open P0550, edit a section, reload and recover the draft, switch tabs without losing the edit, approve the corrected version, save, move to the next pending paper, and reopen the saved version. I checked that the completed paper disappeared from the pending list and that its corrected text and approvals remained. These save tests used the temporary copy, not the real research dataset.

The Python tests also checked that corrections survive a refresh and a simulated new extraction of the unchanged source, that a changed source stops the old approval from making the paper ready, that malformed edits are rejected, and that a paper needs all three current approvals. The final verified suite had 28 passing tests. The browser tests passed at desktop and phone sizes without JavaScript page errors or console errors. I also handled cancelled PDF-image requests so ordinary navigation would not produce unnecessary connection-error logs.

When those changes were tested, your four existing completed reviews were still intact. By the time this log was written, the real saved dataset showed five completed papers, 687 still needing review, and saved manual corrections for P0550 at revision 2. That later state comes from the saved review data; the automated tests did not approve P0550 in the real dataset.

At the same check, all 692 papers still had four nonempty body sections. The current counts were 630 papers using the four-paragraph split, 61 using the wording-and-order split, and one using saved manual sections. Sources were found by a heading in 633 papers, by citation patterns in 44, manually set in one, and still unresolved in 14. There were still 39 uncertain automatic section splits and four Word/PDF differences. These numbers can change as review continues; having four nonempty fields does not prove the assignments are correct.

The reviewer can be started from the project folder with `.\.venv\Scripts\python.exe review_app.py`, then opened at `http://127.0.0.1:8766`. P0550 can be opened directly at `http://127.0.0.1:8766/?paper=P0550`. The supporting instructions are in `REVIEW_GUIDE.md`. The browser is the easier place to edit and approve papers; the generated CSV files remain useful for analysis and checking the saved results.

The main unfinished work is still review of the remaining paper text and section assignments. Uncertain source boundaries, Word/PDF differences, broken text, and possible personal information need to be resolved before those papers are treated as ready. The automated checks help find likely problems, but they do not replace reading the text against the original.

The later research stages have not been implemented or evaluated yet. No paper-quality prediction model has been trained. There are no verified model accuracy results, no completed comparison of different text representations, no completed model-versus-human benchmark, and no finished rules for assigning the format score. The existing grader-adjusted scores are provisional research targets, not model predictions.

Once enough papers have been reviewed, the next work is to start with simple prediction methods using paper length and other straightforward text features, then compare them with numerical text representations from an existing language model. Testing should hold out entire committees so papers from the same committee do not make the results look better than they really are. Any score adjustment and model tuning used for evaluation must avoid using the held-out grades. A human benchmark also needs a reference that does not include the very human grade being evaluated.

This log records the work completed so far and the limits of what has been verified. It does not claim that every local change has been published to GitHub, that every paper is fully anonymous, that every section has been checked, or that the proposal's model experiments are finished.


## 25 October 2026

You asked to have Gemini review the remaining papers because you had already reviewed some. I checked the saved dataset and found eight completed human reviews out of 692 papers, leaving 684 without a completed human review. I kept your completed work and manual corrections separate from the new AI results.

No Gemini connector, command-line tool, or key was initially visible to the agent. After you supplied the key, I saved it in the ignored project `.env` file without printing it. I verified that `.env` is excluded from Git. Ordinary network requests were blocked in the restricted shell, so the API checks and authorized paper requests used the reviewed network-access route. The key successfully listed the models available to this account.

I built `gemini_review.py` and `GEMINI_REVIEW.md`. The runner sends one selected original PDF and its five extracted section fields to Gemini. It does not send the grade targets, grader identities, storage paths, private identity key, or your review notes. Original PDFs can contain personal details. The script does not change the source papers, extracted dataset, manual corrections, or human approval boxes.

The runner skips completed human reviews, papers with partial human checks or notes, and papers with saved manual corrections. It checks for new human work before each request and again before saving a response. Responses are tied to the exact text, sections, PDF contents, model, and instruction version, so reruns can skip matching completed AI reviews and recheck changed inputs. Older AI results are retained in a history folder when replaced.

The first live requests exposed provider problems. Gemini 3.8 Flash repeatedly returned service-overload errors. Google said Gemini 2.5 Flash was unavailable to new users. Other Flash models could answer small connection tests but failed several full-paper requests. I also tried rendered page images and the newer Interactions API to check whether ordinary PDF processing or the older endpoint was the problem. Those attempts also received overload errors. Gemini 3.1 Flash-Lite eventually completed document reviews, and I selected it as the working default. Failed requests receive limited retries with longer waits; authentication and quota errors stop the run, and three consecutive failures pause it.

The first result exposed an important review error: Gemini suggested removing repeated wording that was already in the author's original PDF. I verified that the extraction matched the PDF for that passage. I strengthened the instructions to preserve the author's grammar, repetition, spelling, and awkward prose when faithfully extracted. I added a local PDF-text comparison as extra context. If Gemini still suggests rewriting source-matching prose while saying privacy and section boundaries are fine, the proposed correction is withheld and the text-quality verdict becomes uncertain. The original AI response is retained so this decision can be checked later. This does not make Gemini infallible; its results remain separate suggestions.

The completed three-paper pilot produced two reviews flagging bibliography text mixed into the resolutions section, for P0102 and P0128, and one uncertain review for P0034 because of the unsupported rewrite. The pilot did not edit any of those papers or approve them as human-reviewed. The eight completed human reviews stayed intact.

I added a separate Gemini panel to the local reviewer and filters for AI passes, suggested changes, and uncertain results. The panel shows the summary, affected section, PDF page, suggested fix, and suggested corrected text when available. It does not tick the human approval boxes. Old AI results disappear from the view when the saved text or sections no longer match. I restarted the local reviewer to load the new backend support.

I tested the AI panel in local Chrome at desktop and phone widths using a clearly marked temporary fixture. The panel expanded correctly, displayed the issue, left human checks untouched, and fit the phone screen without horizontal page overflow. The Python test suite reached 41 passing tests. Tests cover key handling without displaying credentials, malformed and contradictory responses, stale results, preserving partial human work, preventing unsupported author rewrites, and resuming a batch without repeating saved reviews or changing the human data.

After the pilot, I started the full remaining run with `gemini_review.py --all`. It skips the three current pilot results and requests the other eligible papers. At the time it was started, the full run was still in progress, not finished. Progress is saved under `artifacts/dataset/gemini_reviews/`: per-paper JSON files, `reviews.csv`, `summary.json`, `run_state.json`, `failures.jsonl`, and `run.log`. The status file distinguishes running, finished, partial, interrupted, and blocked or paused runs. A free API account can still hit request limits or temporary service overload; saved results are kept for resuming.

I also added `--retry-paused` for automatic continuation after temporary failures. It waits 60 seconds before another pass, skips already saved results, and does not retry quota or authentication blocks. A waiting continuation process was arranged to take over after the original batch finishes if that batch pauses or ends partially; it does not run overlapping reviews. The latest progress check during this work showed six saved AI reviews: five suggesting changes and one uncertain. The full batch was still running, and all eight completed human reviews remained preserved.

You then asked for a button to apply Gemini's suggested text instead of copying it into each section. I added **Apply Gemini text** to the Gemini panel when a full set of corrected sections is available. It fills all five draft sections, opens the editor, clears the approval boxes, and keeps the review notes. It does not write to the saved dataset until Save is clicked. I also added **Undo application** to restore the previous text and checks, including an earlier manual draft. Undo information is kept with the browser draft so it survives a reload. The section word counts and transition previews now follow the draft text, including the resolutions-to-sources transition. Suggestions withheld by the source-fidelity check have no corrected text to apply.

The apply-button flow passed in a temporary copy: all five fields were filled, notes were kept, approvals were cleared, the saved text stayed unchanged before Save, reload restored the draft and Undo, earlier manual edits could be restored, and Save wrote a versioned correction without approving it. Desktop and phone layouts were checked in local Chrome with no browser errors. The existing 41 Python tests also passed. No real paper was edited by these tests.

You asked for dark mode in the reviewer. I added a Dark mode / Light mode button in the top bar, a dark color palette for the reading panes and controls, and a saved browser preference. On first use it follows the system appearance. The preference is applied before the page is drawn to avoid a light flash. Local Chrome checks passed for switching both ways, remembering the choice after reload, following the system dark setting, preserving an unfinished review, and fitting desktop and phone screens. No review was saved or changed by those checks.

Later that evening you asked for a status check. The full Gemini run had stopped at 17:42 on paper P0014, although its status file still said it was running. The request had waited exactly the script's 180-second limit for Gemini to reply. That timeout was not treated as a temporary failure, and the generic error message wrongly blamed a local file. I changed the runner so timeouts and dropped connections are retried and then left pending like other temporary failures, and so any crash now records a `failed` state with its reason instead of leaving `running` behind. Two tests cover this.

I compared Gemini's reviews with your own on the ten papers both had covered. On seven, you had saved Gemini's suggested sections almost word for word, mostly removing bibliography text from the resolutions. On three, Gemini was wrong: it expected an international section in two French Revolution crisis papers, and it suggested cosmetic changes in a third. Because you applied Gemini's text before checking it, this is agreement after review, not an independent check. All twelve papers you had corrected by then were in the reviewer's issue queue, but too few unflagged papers had been checked to conclude that the unflagged papers were correct.

You then asked Gemini to split papers by paragraph structure only. I rewrote `gemini_review.py` for this. It now sends only the numbered, redacted Word paragraphs, with no PDF, and Gemini returns where each section starts and which paragraphs to discard as header text. The section text is cut locally from the original paragraphs, so Gemini cannot rewrite the author's wording. An offline check, without API calls, reproduced the existing split exactly for 650 of 692 papers. A three-paper pilot was correct and found header lines and an abbreviation list leaking into the model text. The full run reached 79 papers before you stopped it as more than the task needed. Of those, 49 matched the local split, 26 differed and 4 could not be mapped.

You asked for the local, non-LLM splitter to learn from your manual corrections instead. I compared all 16 saved corrections with the text you started from. Eleven fixed sources that had no recognised heading: numbered notes such as `[1]:` or `{1}`, bare web addresses, endnotes such as `(…)ii`, citation-generator lines with `Container:` and `URL:`, and labels such as "Citations:" or the misspelling "Refrences:". The others fixed header lines leaking into the body, an opening quotation treated as the whole introduction, and national and international paragraphs written in the opposite order.

I changed `sectioning.py` accordingly. It recognises those source formats and labels, and page headers repeated inside a bibliography no longer hide it. A sources run must start with a short entry or a numbered note, so a long body paragraph quoting a dated title cannot start it. Paragraphs that Word split mid-sentence are rejoined before short lines are filtered. This fixed a real bug: in files with one paragraph per visual line, the old splitter dropped the author's lines under 12 words as if they were headers. Paragraph openings such as "Nationally", "Internationally" and "To address" now weigh strongly, and national and international are swapped when their openings say so. Header fields such as "Topic and Date :", "Case:" and "NameofCommittee:" are removed, abbreviation lists stay out of the body, and a short opening quotation joins the paragraph after it unless that paragraph opens a later section.

`scripts/check_sectioning_against_reviews.py` scores the splitter against the human corrections and the Gemini splits. The local splitter went from 1 to 12 of 16 human corrections and from 49 to 65 of 73 Gemini splits. Of the four remaining human cases, P0743's Word file lacks text that you pasted from the PDF, P0550 is the only OCR paper, and P0102 and P0809 had problems in the saved corrections themselves: missing sources entries in one, and a national field containing the rest of the paper in the other. You checked those two papers. Most of the remaining Gemini differences were cases where Gemini discarded the author's own words, such as an opening quotation, a definition or half a sentence.

Across all papers without manual corrections, 46 papers' sections changed. I checked every paper whose body gained or lost more than 15 words; each was a header, citation or abbreviation list being removed, or rejoined author text being restored. I checked all 11 national/international swaps by hand. Papers with unclear boundaries fell from 29 to 7, papers with no sources found from 4 to 1, and papers whose boundaries were inferred across multiple paragraphs from 48 to 24. Six new tests based on your fixes were added; the suite has 52 passing tests.

The change was applied after a backup to `artifacts/dataset_backup_20261025_before_splitter/`. You stopped the reviewer first, so an old copy could not rebuild the sections with the old code on its next save. The section rebuild left all extracted texts, your 16 manual corrections, your review decisions and the review history byte-for-byte unchanged. Training-ready papers went from 25 to 24, because P0175, which you had approved, lost a citation from the end of its resolutions and needs approving again. Gemini results for the 46 changed papers no longer match the current sections and are hidden in the reviewer.

You also asked whether the CSV files should become a SQLite database. Every Save in the reviewer rewrites `candidates.jsonl`, `dataset.csv` and several other files in place, so another reader can see a half-written file and a crash can leave the files out of step. Your approvals and corrections are written more safely. I recommended writing each file to a temporary copy and swapping it in as a quick fix, then moving the changing review data into SQLite once nothing else is writing. Neither change has been made yet.

You committed the download, extraction and sectioning code as `229f8bf`; the later splitter changes are not yet committed. The grade-analytics notebook, its build and verify scripts, and `requirements-analysis.txt` were staged as the next group. The staged notebook has its saved results cleared, because they contained per-paper grade statistics and per-grader agreement tables; your local copy keeps them.


## 26 October 2026

You asked for a check of the new splitter on random papers. I added `--sample` and `--seed` to `gemini_review.py`, so Gemini can split a uniform random sample of the eligible papers rather than the flagged papers first. A run with `--sample 40 --seed 20261026` completed without failed requests: 37 new splits plus three results already saved and still current.

Gemini's split matched the local split on 37 of the 40 papers. Of the three differences, P0668 was again Gemini discarding the author's opening definition, and P0265 differed only inside the bibliography, which is excluded from model input. P0283 was a real local error: the author labelled the second paragraph "On a international level" but left the national paragraph unlabelled, and the swap rule needed both labels.

I loosened the swap rule so one clear label is enough, unless the resolutions paragraph itself opens with "Nationally" or "Internationally". That exception matters: in P0402 the author's labels are shifted by one paragraph, and the content-based split was already right. Papers like that now get a new `opening_cue_conflict` flag, which puts them in the reviewer's issue queue with an instruction to decide from the content. Four papers have it: P0069, P0255, P0402 and P0447. "Within our borders" and "On a continental level" were added as openings. I also found that the pipeline was not clearing the new splitter flags before a rebuild, which could have left outdated flags on a paper, and fixed it.

The rebuild changed four papers, P0063, P0283, P0371 and P0775, each now with the paragraph labelled national in the national section. Texts, manual corrections, review decisions and review history were unchanged, and 24 papers remain training-ready. The scoring script now gives 14 of 16 human corrections and 98 of 107 Gemini splits; the two human cases left are the OCR paper and the paper whose Word file lacks text. The test suite has 53 passing tests.

Gemini's agreement is not proof that a split is right, since both can make the same mistake. On this sample it found one local error in 40 papers, which is consistent with a low error rate but too small a sample to measure it precisely.

You asked which papers really still need a manual check. Most remaining flags now mark cases the splitter handles reliably or that were checked against your corrections, such as sources found by citation pattern, swapped national and international paragraphs, and opening quotations. I added a **Needs manual check** queue to the reviewer, now its default. It lists pending papers with a paragraph labelled for another section, two near-equal splits, a boundary inside a paragraph, an unsplittable paper, a PDF without readable text, Word/PDF or OCR problems, or a Gemini result that moves text between body sections. Gemini results that only drop words are not counted, because in every reviewed case they had discarded the author's own text. Thirteen papers are in the queue; each shows its reasons above the section text. Three tests were added, and the queue was checked in headless Chrome. All 56 tests pass.

You then ran a second random check, `gemini_review.py --sample 40 --seed 7`, on different papers. All 40 Gemini splits matched the local sections. Thirty-nine of those papers had the plain four-paragraph structure, two had sources found without a heading, one had more than four body paragraphs, and 22 had repeated page headers inside the paper. None needed a swap or an opening-quotation rule, so those rules are covered by the earlier hand checks rather than by this sample. Across both random samples, the local splitter matched Gemini on 77 of 80 papers; the one real local error found was fixed, and Gemini was wrong in the other two.

You confirmed that manually checking all 692 papers was not practical. I therefore separated two questions that had previously been combined. A paper can have a section split that is sufficiently validated for a provisional local experiment even when a person has not completed every privacy and quality approval box. The baseline dataset now excludes the small **Needs manual check** queue and includes the other automatically redacted papers. Results from this larger set remain provisional because automatic redaction cannot prove that every identifying detail is gone.

I added `baselines.py` and `test_baselines.py`. The experiment compares a committee-mean prediction, paper length alone, and hand-crafted features. The hand-crafted features include the length of each rubric section, overall length, sentences, word length, lexical diversity, numbers, mentions of treaties and UN bodies, proposal wording, and reference-list size. The model is a regularised linear regression. The regularisation setting is selected using only training committees.

The evaluation holds out whole committees and repeats the split ten times. Features and targets are centred within committee because the proposal asks the model to rank papers within their committee. It reports within-committee Spearman and Pearson correlations, error in points, confidence intervals made by resampling committees, and a chance comparison made by shuffling labels only within committees. The output records fingerprints of the input file and eligible paper list so a later run can be tied to the exact dataset state.

The latest full provisional run used 681 section-cleared papers from all 24 committees and excluded the 11 papers still in the manual-check queue at that snapshot. On the total score, length alone reached a mean within-committee Spearman correlation of 0.524, while the hand-crafted features reached 0.647 with a committee-bootstrap interval from 0.602 to 0.692. The hand-crafted total-score Pearson correlation was 0.685 and its centred error was 5.37 points. Its permutation result was beyond all 1,000 shuffled runs (`p=0.001`, the smallest value possible with that many shuffles). Among individual criteria, resolutions was strongest at 0.677 Spearman; introduction and format were weakest at about 0.409 and 0.389. The format result is only diagnostic because the proposal calls for fixed document-format rules.

These numbers show that the experiment code finds real predictive signal and that simple features improve over length. They are not yet the final claimed model performance: most papers have not received manual privacy approval, the corrected labels are still provisional, and the frozen language-model representation and human benchmark have not been run.

The reviewer was put back online at `http://127.0.0.1:8766/` with **Needs manual check** as the default queue. It initially contained 13 papers. While the baseline work was running, two more were completed, leaving 11 at the latest check. Saved reviews and corrections stayed intact. A new baseline run can include newly cleared papers without changing the evaluation procedure.

The complete Python suite now has 61 passing tests, including feature extraction, committee-disjoint folds, committee centring, ridge fitting, and the within-committee permutation test.

## 29 October 2026

We moved into the first frozen NLP experiment. The current dataset has 692 papers,
683 section-cleared papers, nine unresolved manual-check cases, and 28 papers with
completed human approval. The previous 681-paper baseline snapshot is retained.

Added `embeddings.py`, `requirements-nlp.txt`, and five tests in `test_embeddings.py`.
The encoder runs locally using a pinned MiniLM revision. Long sections are chunked
by tokenizer offsets, pooled with token-count weights, normalized per section and
concatenated. Embedding artifacts store paper IDs and section hashes; evaluation
rejects stale text. No paper text was uploaded. Downloading the model required
permission after the sandbox blocked Hugging Face connections.

Extended `baselines.py` to compare embeddings alone and embeddings with hand-crafted
features alongside the three existing baselines. Added positive-definite/dual ridge
solves and reused eigendecompositions across penalties, with equivalence tests.
All approaches used the same 683 papers and committee folds, with ten repeats,
five outer folds, inner committee validation, and 1,000 within-committee permutations.

The complete run is in `artifacts/baselines/minilm/`, including `REPORT.md`.
Total-score mean committee Spearman was 0.523 for length, 0.648 for hand-crafted,
0.623 for embeddings, and 0.664 for combined features. Combined RMSE was 5.22
versus 5.38 for hand-crafted features. The paired bootstrap improvement in Spearman
was +0.0165 with a 95% interval of -0.0272 to +0.0595 (10,000 resamples of the
24 committees, seed 20261029). This is a small observed increase, not established
superiority. Criterion-level results were mixed; embeddings alone underperformed
hand-crafted features on every criterion. Keep the simpler baseline as the reference
and test criterion-specific section representations next. No fine-tuning was done.

All 66 tests pass with the installed NLP dependencies. Cached embeddings were
successfully reused with `--offline`. Original papers, saved reviews and manual
corrections were unchanged. Human benchmarking, format rules, and label-sensitivity
analysis remain outstanding.

### Own-section experiment

Tested each content criterion using its own 384-dimensional section embedding,
alone and with the unchanged hand-crafted features. Added `--section-specific`
and explicit target-to-feature mappings to the evaluator. Format and direct total
prediction are excluded from the new variants. No new encoder download or inference
was needed. Results are in `artifacts/baselines/minilm_sections/`; the report and
paired comparisons can be regenerated with `python -m scripts.report_section_experiment`.

The experiment used the same 683 papers, 24 committees, ten repeats, five folds,
and penalty grid as the first NLP experiment. Input and eligible-ID fingerprints
match, and all original five models' summary rows reproduced exactly.

Mean committee Spearman for hand-crafted features versus own-section-plus-features
was 0.409 versus 0.375 for introduction, 0.516 versus 0.489 for national, 0.506
versus 0.516 for international, and 0.681 versus 0.686 for resolutions. All four
paired 95% committee-bootstrap intervals for these differences include zero.
Own-section embeddings alone also underperformed all-section embeddings for
introduction and national, with exploratory intervals below zero. Section restriction
does not establish a better representation. Keep hand-crafted features as the
reference while completing target validation and human benchmarking before fine-tuning.

All 67 tests pass, including section-block mapping in a reordered embedding
artifact, malformed-block rejection, and content-only prediction coverage.

### Label reliability and human agreement

Added `reliability.py` and five tests covering exclusion of every held-out grader
score from reference fitting, shrinkage, missing peers, disconnected refits, and
the effect of pooling graders with different strictness on rank correlations.
All 72 tests pass. The analysis ran locally and wrote `artifacts/reliability/`,
including a report, per-criterion sensitivity and agreement tables, per-paper label
changes, refit diagnostics, and input fingerprints. No source data or targets changed.

The 1,965 source grades contain two invalid rows and two valid all-zero rows;
1,961 are retained. Current corrected labels reproduce the saved candidate targets
exactly. All 24 current committee graphs and all 68 grader-excluded reference fits
are connected. No current corrected values exceed the configured rubric bounds.
The eligible cohort fingerprint matches the 683-paper NLP experiments.

Total-score rank agreement between the current targets and each tested alternative
exceeds 0.999: no shrinkage, priors 0.5 and 2, including the valid all-zero grades,
and using raw means. Individual absolute-score changes can nevertheless be large:
the maximum total shift is 16.43 points when zero rows are included. These tests
compare labels; model fitting was not repeated under the alternative targets.

Primary human agreement requires at least two separate peer grades and includes
1,668 assessments of 549 papers across 19 committees. Calculate each grader's
correlation on their papers, average graders within committee, then committees
equally. Mean Spearman is 0.607 for total (95% committee-bootstrap interval
0.563 to 0.654), 0.570 for resolutions, 0.490 national, 0.464 international,
0.351 introduction, and 0.300 format. The pooled-human total correlation is only
0.367, illustrating the effect of mixing differences in grader strictness.

Corrected-reference diagnostics exclude every grade by the held-out grader in
their committee before refitting paper and grader effects. They are saved separately,
as are supplementary comparisons with just one peer. Reference zero points can
shift after excluding a grader, so corrected-reference errors need care. None of
these numbers is a grading ceiling or evidence that the model beats humans: the
earlier model experiments use different references and paper coverage. A fair
model-versus-human benchmark with common independent reference judgments remains
unfinished. Rankings appear stable under the tested label assumptions; stronger
NLP representations can be explored, while weak criteria and large absolute label
shifts need targeted review before fine-tuning or absolute-grade claims.

### Model-versus-human benchmark

Added `benchmark.py` and three tests in `test_benchmark.py`. Each held-out human
grade and the model's prediction for the same paper are scored against one common
reference: the mean of at least two other graders on that paper. The model uses
the existing committee-held-out predictions from the first NLP experiment, averaged
over ten repeats, so no grade from the evaluated committee trained it. Per-grader
Spearman is computed on each grader's own papers for both scorers, then averaged
within committee and across committees. Differences are paired by committee and
bootstrapped 10,000 times. No model was retrained and no inputs were changed.

The coverage matches the reliability analysis: 1,668 assessments of 549 papers in
19 committees. The human column reproduces the reliability report exactly.

| Criterion | Human | Hand-crafted (diff, 95% CI) | Embeddings + hand-crafted (diff, 95% CI) |
| --- | ---: | --- | --- |
| Introduction | 0.351 | 0.395 (+0.044, -0.026 to +0.110) | 0.376 (+0.025, -0.074 to +0.129) |
| National | 0.490 | 0.484 (-0.006, -0.061 to +0.045) | 0.474 (-0.016, -0.091 to +0.050) |
| International | 0.464 | 0.466 (+0.002, -0.081 to +0.081) | 0.480 (+0.016, -0.034 to +0.068) |
| Resolutions | 0.570 | 0.654 (+0.083, +0.033 to +0.133) | 0.696 (+0.126, +0.070 to +0.185) |
| Format | 0.300 | 0.349 (+0.049, -0.055 to +0.141) | 0.273 (-0.027, -0.131 to +0.078) |
| Total | 0.607 | 0.626 (+0.018, -0.025 to +0.066) | 0.665 (+0.057, +0.006 to +0.111) |

The grader-excluded refitted reference gives the same results to three decimals.
Only 7 of 1,936 assessments have a refitted reference that differs from the raw peer
mean, because most papers in a committee share the same grading panel.

On these references, the models rank papers about as consistently with peer graders
as a single human grader does, and better than a single grader on resolutions. This
does not mean the model grades better than people. Its training targets are
consensus labels averaged over several graders, so it is compared with one noisy
grade. The embedding model was also chosen after earlier exploratory runs. Twelve
intervals are unadjusted, and the total-score interval only just excludes zero.
Absolute-score agreement was not tested. The panel comparison (two humans plus the
model versus three humans), format rules, and a final independent evaluation are
still outstanding. All 75 tests pass.

### Panel replacement

A full three-humans versus two-humans-plus-model comparison would leave no
independent reference, because papers have at most three or four graders. The
benchmark therefore holds one grader out as the reference. It then compares a
panel of the remaining graders with the same panel where one member is replaced by
the model. Every reference and replacement choice is used. The model takes the
replaced grader's own mean and spread over their papers in the committee, so the
swap changes only the per-paper ordering. Two tests check that the reference grade
never enters a panel and that the replacement keeps the grader's scale.

This gives 3,420 panel comparisons of 549 papers in 19 committees; 3,168 are
two-human versus human-plus-model panels. The all-human panel matches the earlier
agreement figures. Replacing a grader with the model made no detectable difference
for total, introduction, national, international or format. The total difference was
-0.005 for hand-crafted features (95% interval -0.026 to +0.017) and +0.011 for
embeddings plus hand-crafted (-0.011 to +0.033). For resolutions, the model panel
was slightly better: +0.022 (+0.001 to +0.045) and +0.037 (+0.018 to +0.057).
Adding the model to the smaller panel helped about as much as adding the second
human: +0.074 and +0.090 for total, against +0.079 for the human.

Within committee rankings, the model can stand in for one grader of a panel with
little measurable loss. The same limits apply: the model was chosen after earlier
exploratory runs, the intervals are unadjusted, only rankings are compared, and
results stay provisional until privacy review and a final independent evaluation.
All 77 tests pass.

### Final model

None of the evaluations used a fixed 70/15/15 split. With 24 committees, a 15% test
set would hold only three or four committees. Each evaluation instead held out a
fifth of the committees as the test set, chose the penalty by committee-held-out
validation inside the remaining four fifths, and rotated this ten times. Those
results estimate how the procedure performs on new committees. No single saved
model existed yet.

Added `final_model.py` and four tests in `test_final_model.py`. `train` fits the
hand-crafted ridge model on all 683 section-cleared papers from 24 committees. It
uses the same features, within-committee centering and penalty grid as the
evaluation, with each criterion's penalty chosen by committee-held-out validation.
The model was saved to `artifacts/model/handcrafted.json`. The chosen penalty was
100 for every target except resolutions, which used 10. The largest total-score
coefficients are resolutions length, lexical diversity, word count, mean word
length, proposal wording and bibliography length.

`score` ranks a batch of papers within each committee and reports predicted
deviations from the batch, not absolute grades. Committees with a single paper are
rejected. The tests cover a save/load round trip, ranking within a new committee,
unaffected scores when every paper in a batch gains the same features, and format
marked as diagnostic.

Scoring the training papers gives a mean committee Spearman of 0.667 for total.
The committee-held-out estimate was 0.648, so the model shows little overfitting.
The 0.648 is the figure to quote; the fitted model has no test set of its own.
All 81 tests pass.

### Format rules

You supplied the official AUBMUNC 2026 position paper guide through a temporary
download link. It was saved only to the session scratchpad and read locally. Its
format rules are: one page of content with references from page 2; Times New
Roman 12; single spacing with a skipped line between paragraphs; 1-inch margins;
justified text; a header with country, committee, topic and delegate ID; a coat of
arms at the top right; four untitled sections; endnotes on actions; a
"References:" page with at least eight MLA 9 sources; and third-person writing.
The guide does not say how many of the five format points each rule is worth.

Added `format_rules.py` and seven tests in `test_format_rules.py`. The checks read
the original Word and PDF files. Word supplies declared settings, resolved through
direct formatting, character styles, paragraph styles, document defaults and theme
fonts. The PDF supplies the rendered result. Only pass/fail values and measurements
are written; header text and IDs are not.

Each check was compared with the rendered PDFs and corrected where they disagreed:

- **Font:** 378 papers render in Times New Roman, but the Word lookup failed them.
  Their text uses the theme's complex-script slot, which is empty, so Word falls
  back to the theme's Arabic entry, Times New Roman. The PDF's named fonts now
  decide the check, and Word decides only when the PDF fonts are unnamed. The two
  agree on 657 of 667 papers.
- **Spacing:** Word's automatic paragraph spacing renders as 14 pt and now counts
  as a skipped line. Word's default 8-pt gap does not.
- **Line spacing:** papers passing the single-spacing check render with a 13.8 pt
  line pitch, and failing papers at 14.5 to 16 pt.
- **Header:** many papers write "Country:" or a role label in special committees
  (Role, Representation, News Outlet Name, Case for the ICC), so these variants are
  accepted. The exact guide labels are recorded separately: 367 of 689 papers use
  them. When Word has no header text, the top of the PDF is read.
- **Endnotes:** 140 of 153 papers failing the endnote check show no superscript
  markers on PDF page 1.
- **Section titles:** a test showed that a title before the first body paragraph
  was missed, and this was fixed. Three papers have titled sections.

On 683 section-cleared papers, pass rates range from 60% for the blank line
between paragraphs, 65% for single spacing and 67% for third person, up to 99% for
size 12. The provisional score gives one point to each guide area (page layout,
typography, header, structure, references), split among its checks. Its
within-committee Spearman with the grader-corrected human format label is 0.299
(95% interval 0.221 to 0.376). The mean is 4.36 of 5, against a human mean of 3.83.

Human format grades follow some rules more than others. Passing papers score
higher when the body fits on page 1, the text is justified, endnotes are present,
and there is a references label with eight or more sources. The gaps are 0.28 to
0.33 points. Graders barely reflected blank lines (+0.03), the top-right image
(+0.07) or first-person pronouns (-0.05). The rules cannot tell a coat of arms
from a flag, and they do not check MLA style. The point weights need confirming
with the organisers. All 88 tests pass.

### Grader-matched weights and the coat of arms

You chose to weight the rules by what graders actually rewarded. The new score,
`format_points_fitted`, starts at 5 and deducts a fixed penalty for each failed
rule. The penalties are nonnegative least-squares coefficients of the human format
label on the pass/fail checks, both centred within committee. A test confirms
that known penalties are recovered regardless of committee leniency.

The emblem check was rebuilt first. The original check counted only stored
images, so it missed 22 of the 48 papers it reported as having no emblem. Their
emblems were vector drawings, or tiled images whose largest tile sat outside the
search area (two Moroccan coats of arms). The check now renders the top-right
corner, blanks visible characters, and looks for a solid block of ink at least
20 by 15 points. It matched a hand review of all 48 papers. Blanking whole text
lines had erased one logo, because line boxes ran under it through trailing
spaces, so only visible characters are blanked now. One paper is a phone scan,
and its emblem check is left unknown.

With the emblem measured properly, a missing emblem costs 0.37 points. The largest
penalties are for section titles (0.61, three papers), Times New Roman (0.46), a
missing emblem (0.37) and size 12 (0.31). Justified text, body on page 1,
endnotes, the header and eight sources each cost 0.15 to 0.19. Graders gave no
detectable extra deduction for margins, blank lines, third person or the
references label.

On held-out committees (five folds, ten repeats), the fitted penalties reach a
mean committee Spearman of 0.347 (0.272 to 0.423). The equal-area score reaches
0.308. The difference, +0.040 (-0.011 to +0.091), is not clearly above zero. Paper
length alone reaches 0.347 on the same format labels, and the hand-crafted text
model 0.384. Graders' format marks therefore partly reflect the paper's length or
completeness, not only the guide's rules.

A local image model can classify the emblem. `coat_of_arms.py` runs the pinned
CLIP ViT-B/32 model on each emblem crop on CPU. It labels each crop as a coat of
arms, flag, logo, page or photo. On 64 randomly sampled crops it agreed with a
hand review on 63; the miss was South Korea's emblem, called a flag. All 36
"flag" predictions across the 665 crops were reviewed by eye, and none was a
flag. They were emblems with flag colours, from Turkey, South Korea, Iran,
Switzerland and Guatemala. The logos were news channels in the news-network
committee and club crests in UEFA, as those committees expect. No 2026 paper
used a flag, so the classifier is kept as a review aid rather than a scored rule.

All 91 tests pass.

### Does the emblem match the paper's country?

You asked whether a model can tell which emblem a paper needs. Each header names
the country, so this is a matching problem. It was tested in the session
scratchpad; no project code was added. The countries were read from the PDF
headers of 625 of the 665 emblem crops and normalised from about 250 spellings to
114 countries. Country names are not personal data; no other header text was kept.

Asking CLIP by name ("the national coat of arms of Spain") among the 114
countries put the paper's own country first for 353 of 624 emblems (57%) and in
the top five for 500 (80%). That is too unreliable for scoring.

Comparing images worked better. For the 589 papers from the 79 countries with at
least two papers, the most similar emblem from another paper belonged to the same
country in 567 cases (96%). The other 22 were reviewed by eye. Three are clearly
wrong: P0398 (Portugal) uses Spain's coat of arms, P0113 (Ireland) uses the UK
royal arms, and P0254 (Iran) uses the Iranian army insignia. P0056 (Iran) uses an
unrelated app-style logo. Four use older or historical emblems that may be
acceptable: Libya's 2011 hawk, Mexico's imperial arms, an Algerian seal and a
Turkish crest. The other 14 are valid variants, including Syria's new 2025 eagle.

This peer comparison cannot check the 36 papers from countries that appear only
once, or committees that use logos, club crests or characters. A reference image
per country would cover single-paper countries. Wrong emblems are rare, about four
clear cases in 589, so the screen is best used to flag papers for review, not to
deduct points automatically.

### Grading a new paper

You asked whether a new position paper can be graded yet. Before this step it
could not. The model only scored papers already in the dataset format, and only
as deviations from their committee batch. There was no single command that takes
a paper's files and gives a grade.

`grade.py` now does this. It takes a paper's Word file, its PDF, or both, and
reads the text and sections with the same functions as the training pipeline. It
grades the four content criteria with the saved model, placed against the 2026
cohort. Format starts from 5 and loses the fitted penalty for each failed rule,
then is moved onto the human format scale, because graders rarely award a full 5.
The report gives each criterion with its typical error, the failed format rules,
the rules that could not be checked, and any problem that sent training papers to
manual review. With several papers it also ranks them. No paper text is written.

To support this, `final_model.py train` now also saves the cohort's mean features
and mean labels. The ranking penalties and coefficients are unchanged. The
per-paper part of `format_rules.py` was moved into `paper_checks`, so that
`grade.py` and the corpus run share it.

`final_model.py evaluate` measures how good a lone grade is. It trains on four
fifths of the committees, grades the papers of the rest as if they had no
committee peers, and fits the format penalties on the training committees only.
Over 683 papers in 24 committees:

| | Model error | Cohort-average guess | One human vs the other graders | Model vs the other graders |
| --- | ---: | ---: | ---: | ---: |
| Introduction (15) | 1.2 | 1.3 | 1.9 | 1.6 |
| National (20) | 1.8 | 2.0 | 2.6 | 2.3 |
| International (20) | 2.0 | 2.2 | 2.6 | 2.4 |
| Resolutions (40) | 3.7 | 4.5 | 4.6 | 4.5 |
| Format (5) | 0.5 | 0.5 | 1.0 | 0.7 |
| Total (100) | 8.0 | 9.1 | 9.6 | 9.7 |

A lone grade is rough. The total is off by about 8 points out of 100, against 9 for
giving every paper the cohort average. The model does most to improve on that
guess for resolutions. Across committees, lone grades reach a Spearman of 0.39,
against about 0.65 for ranks within one committee. Committee leniency and topic
explain much of the spread in grades, and the text cannot show them. A single
human grader is about as far from their colleagues as the model is. That is not a
claim that the model grades as well as a person: each human grade includes the
grader's own offset, and the model's smooth predictions are rewarded by an
absolute-error measure.

On 60 training papers graded from their original files, `grade.py` reproduced
the stored pipeline. The content grades were within 0.06 points, and the failed
format checks were identical. All 95 tests pass.

### Correction: grading follows the proposal

You asked whether leniency had been removed and whether the proposal had been
followed. Grader leniency is removed within each committee: each grade is modelled
as the paper's quality plus the grader's offset, and the labels are the corrected
scores. Leniency across committees cannot be removed. None of the 69 graders in
2026 marked papers in more than one committee, so a committee whose whole dais was
lenient looks the same as a committee with stronger papers. The proposal says this
in section 2.4 and gives the remedy: the model predicts each paper's position
within its committee, and the user sets one grade distribution for the conference
on which papers are placed by position.

The previous step did not follow that. It graded lone papers against the whole
2026 cohort, which brings committee leniency back in. That is why those grades
were rough: the total was off by about 8 points, against 9 for guessing the
average. That approach has been removed. `final_model.py` no longer has `grade` or
`evaluate`, and their output file was deleted. The model now saves only the mean
and spread of the 2026 corrected labels as a default distribution.

`grade.py` is now the deployment tool described in the proposal. It takes one
committee's papers, as files or a folder, and refuses a single paper. For each paper
it reports:

- **Standing:** the rank, and a likely rank range from the model's held-out
  typical error (5.4 points on the total).
- **Grade:** the paper's position placed on the conference distribution, using the
  normal quantile at its mid-rank. You set the mean and spread with `--mean` and
  `--sd`; the defaults are the 2026 values, 70.0 and 11.1.
- **Criteria:** the paper's rank on each content criterion.
- **Format:** the score from the fixed rules, with each failed rule and its penalty.

Given the dais's grades, it adds the proposal's three flags:

- **Strictness:** papers marked by a grader whose offset within the committee is
  at least 9 points.
- **Grader vs grader:** a paper whose graders are at least 28 points apart.
- **Model vs consensus:** a paper where the model and the corrected dais consensus
  are at least 10.8 points apart.

The first two thresholds are the top tenth of 2026; the third is twice the
model's typical error.

On the 2026 Commission on Crime Prevention and Criminal Justice, 28 papers from
the training data with their real grades, the ranks agreed with the corrected
labels at a Spearman of 0.55. No flags were raised, because the three graders'
offsets were within 1.6 points. The flags were also checked with synthetic grades.
All 97 tests pass.

Three other parts of the proposal are still open:

- the gradient-boosted baseline on the hand-crafted features;
- the baseline that reuses the predicted total as each criterion's estimate;
- the error and subgroup checks.

### How to tell which approach is better

You asked how to decide between approaches. The rule used throughout this
project is to fix the goal and the measure first. Every option is then run on the
same held-out committees, and the per-committee differences are compared with a
bootstrap interval. An option counts as better only if that interval excludes zero.

For the two grading approaches, the within-committee order is identical. The
cohort grade and the proposal's position grade differ only in where whole
committees land. So the deciding question is whether the text explains why some
committees received higher grades. It was tested in the scratchpad. A model was
trained on the other committees, and each held-out committee's average predicted
quality was compared with its average label, across all 24 committees. Committee
average labels vary with a spread of 8.1 points. The text-predicted averages vary
by only 1.8 points and are unrelated to them: Spearman 0.02, permutation p = 0.92
with 10,000 shuffles.

The text therefore gives no evidence that higher-graded committees wrote better
papers. Their higher averages look like leniency or topic, which supports the
proposal's design. This cannot prove that every committee was equally strong. That
needs a grading design that links committees, such as a few anchor papers graded
by members of every dais.

### Coat-of-arms review check

The emblem check from the scratchpad experiment is now project code.
`scripts/fetch_emblem_references.py` asks Wikidata for each sovereign state's
coat of arms, or its seal where none is recorded. It downloads 198 images from
Wikimedia Commons, and the sources are listed in `manifest.csv`. Turkey has no
official coat of arms.

I made one mistake here. A first test request to the Wikimedia API carried your
email address in its User-Agent header. Your email should not go to an outside
service without your agreement. The project code uses a generic User-Agent.

`coat_of_arms.py` still classifies each emblem as before. It now also reads the
country from the header and compares the emblem with every other paper's emblem
and with the references. A paper is flagged when the most similar emblem belongs
to another country. Three fixes came out of checking the results:

- **Lost spaces:** PDF text can drop spaces, as in "ofAustralia". The text is now
  split before each capital that follows a lowercase letter.
- **Whole words:** country names are matched as whole words. Plain substring
  matching had read "Arirang TV" as Iran.
- **Outlet and club names:** names under a news outlet, club or representation
  label are kept as written and compared only with other papers. Matching them
  to countries had read "NHK World-Japan" as Japan and flagged correct outlet logos.

Results:

- **Matched:** 601 emblems matched their country.
- **Flagged:** 22.
- **No reference:** 27, mostly outlets, clubs and historical figures that appear once.
- **No label:** 15 had no country label.

Every flag was checked by eye on an image sheet. Four are clearly wrong: P0398
(Portugal) uses Spain's arms, P0113 (Ireland) the UK royal arms, P0254 (Iran) an
army insignia, and P0679 (Sudan) South Sudan's emblem. P0679 is new; the
references found it. Three are historical or unofficial: Turkey P0766, Libya
P0369 and Mexico P0514. One is a bad crop that took in header text (P0745). The
other 14 are valid variants.

This corrects the earlier entry. P0056 is the Arirang TV paper in the news
committee, not an Iran paper, so its logo is not a wrong emblem.

`emblem_bank.npz` saves the references and the 2026 emblems that matched. With
it, `grade.py` now checks each new paper's emblem and lists a mismatch as a flag.
On P0398, P0679 and P0010 it flagged the first two and passed the third.

### Error and subgroup checks

`error_analysis.py` takes the held-out predictions from a baselines run. It looks
for groups of papers the model under- or over-rates, with intervals that resample
whole committees. Results for the hand-crafted total (683 papers):

- **P5:** P5 delegations' papers are under-rated by 1.6 points (+0.4 to +2.8), the
  only subgroup whose interval excludes zero. Graders gave these papers more than
  their features predict. That could be stronger delegates, who are often given P5
  seats, or graders favouring major powers. With about thirteen subgroups, one such
  result could be chance, so it should be rechecked next year.
- **Section splitting:** papers split by cues or after manual review are
  over-rated by about 3 points and have larger errors (6.8 and 5.7 against 4.2),
  but their intervals include zero.
- **No detectable bias** by length, number of grades or grader disagreement.
- **Committees:** rank agreement ranges from 0.46 to 0.84. Special committees
  average 0.63 against 0.66 for the others.
- **Largest errors:** papers graded 20 to 33 points below their committee that the
  model put near average. In four of the five largest, a grader gave 0 for a whole
  criterion. Paper text was not read; these papers are listed for you to read
  locally.

Two artefacts were removed. Residuals are centred within committee, so a
committee-level grouping always averages zero. The four-grade group sat almost
entirely in one committee. Levels like these are now marked "not judged".

### The two remaining proposal baselines

`baselines.py` now also runs the two baselines named in the proposal. The first
is gradient-boosted trees on the hand-crafted features, with tree depth and rounds
chosen inside the training committees only. The second reuses the predicted total
as each criterion's estimate. The full run used the same 10 repeats and committee
splits as the earlier frozen-embedding experiment. The ridge model's total result
(0.648) reproduced exactly, so the comparisons are paired.

Boosted trees did not beat ridge on any criterion. On the total they were 0.009
lower, with an interval from -0.027 to +0.010. Ridge stays the model.

The reused total came close on every criterion. It trailed the per-criterion
ridge models by 0.06 on the introduction, 0.04 on national and international, and
0.03 on resolutions. Only the resolutions interval excludes zero, and only just.
Graders' criterion marks mostly follow their overall impression of a paper. The
criterion models add a small amount of criterion-specific signal, so they are
reading the content, but the margin is thin. This matches the proposal's warning
about noisy criteria.

The first attempt with histogram-based boosting took over 10 minutes per repeat.
Exact boosting, with one fit per depth scoring every round count, cut this to about
2 minutes. All 107 tests pass, including new tests for both baselines, the emblem
matcher and the subgroup checks.

### Award check: top-k agreement

You asked for the award-accuracy check from the decision case. `awards.py`
measures how often a scorer's top *k* papers in a committee match a reference's top
*k*, for *k* = 1, 3 and 5. It reuses the held-out predictions and the reference
construction from `benchmark.py`, so no model was retrained. Tied grades count as
the expected overlap under random tie-breaking, because a tie is not a choice.

For the deployed hand-crafted model, a single held-out grader and the model agree
with the other graders' top papers about equally often. At *k* = 1 the shares are
0.19 and 0.18. At *k* = 3 they are 0.36 and 0.39, and at *k* = 5, 0.45 and 0.47.
Chance is 0.04, 0.12 and 0.18. Every paired interval includes zero. Replacing one
grader of a panel with the model changed agreement by +0.02, +0.06 and +0.02, all
with intervals including zero. Dropping that grader without a replacement lowered
agreement at *k* = 5 by 0.045 (−0.085 to −0.006).

The length-only scorer was clearly worse than a human at every *k*. The measure can
therefore tell a weak scorer apart. The embeddings model was +0.15 at *k* = 1 (−0.01
to +0.30) but −0.02 at *k* = 3. With this many comparisons that is not a finding.

The surprise is how little the graders agree at the top. One grader picks the same
best paper as the mean of the others only 19% of the time. Awards based on any
single grade are weak, whether the grade comes from a human or the model.

At *k* = 1, one conference gives 19 data points and an interval about 0.34 wide.
I therefore limited the pilot's top-*k* success rule in the decision case to
*k* ≥ 3. The decision case's "TO COMPUTE" item is replaced with these results. It
now says the model may be one of three grades in the ranking that feeds awards, but
must never choose awards alone. All tests pass, including five new tests for the
tie handling and grouping.

### Ranking page

You asked for a front end to try new papers. `grade_app.py` serves a local page
at http://127.0.0.1:8767. Papers are added by dropping files, choosing files or
choosing a folder. The page sends them to the local server and shows the
`grade.py` ranking as a table, with a detail row per paper and a CSV download. It
follows the review app's safeguards: it listens on localhost only, checks the
host, origin and a session token, and sets a strict content-security policy. Paper
text never appears in a response.

Uploaded files live in a temporary folder only until the batch is ranked. The
folder is deleted even when ranking fails, and the whole upload area goes when the
server stops. After a test run the batch folder was empty. CLIP is loaded once per
server run and read offline. To share code with the page, `grade.py` gained
`load_inputs`; the command line behaves as before.

An end-to-end run sent six CCPCJ papers from 2026 through the same HTTP calls the
page makes. They came back ranked 1 to 6, with likely-rank ranges, format scores
from 4.6 to 5.0, and all six emblems matching. A second ranking of the same batch,
a single paper and a .txt file were each refused with a clear message. All 116 tests
pass, including four new tests for upload handling, cleanup and the access checks.

### Gemini on 10 random papers

You asked for Gemini to grade 10 random papers, to see whether it agrees with the
model, and to check their section splits. No rubric descriptors are on file, so on
your instruction to use the old rubric, Gemini graded the four content criteria
against the 2026 maximums. I wrote the rubric wording from the criterion names.
The papers come from one randomly chosen standard committee, because the model
only ranks within a committee. With seed 20261030 that was the Human Rights
Council, which has 40 papers. Gemini (`gemini-3.1-flash-lite`, temperature 0)
received the four body sections plus the committee, topic and country.

Split check: all 10 body splits were correct. Nine matched exactly. On P0313,
Gemini agreed on all four body sections but dropped five short paragraphs (about
20 words) from the bibliography as page furniture. Sources are not model input,
but three reference-count features read them, so the effect is small.

Rank agreement on the content total, across the 10 papers: Gemini against the
chairs 0.42, the model against the chairs 0.14, Gemini against the model 0.13.
On the full 40-paper committee the model's total-score Spearman is 0.77. The
sample therefore landed on a bad draw for the model, and shows how noisy 10
papers are: a Spearman from 10 papers has a 95% range of roughly ±0.6. The model
placed the chairs' second paper (P0313) last and their eighth (P0093) second.
Gemini's top three held one of the chairs' top three, and the model's held none.
By criterion, Gemini agreed with the chairs most on international (0.67) and
introduction (0.57). The model agreed most on resolutions (0.65) and was
negative on international (-0.55). Nothing here is statistically established. A
real comparison needs whole committees. All 119 tests pass.

### Decisions recorded from discussion

**No SLM in the deployed model.** The proposal used a small local language model
(MiniLM) for representation, and allowed fine-tuning only if the frozen version
showed signal. It did not. Frozen embeddings alone scored 0.623 against 0.648 for
hand-crafted features, and lost on every criterion. Adding them to the features
gained 0.017, with an interval from -0.027 to +0.060. Own-section embeddings did
not help. Two human graders agree at only 0.607, and with 24 committees a gain
must exceed about 0.04 to be detected. The reused-total baseline shows that
criterion marks mostly follow one overall impression. Fine-tuning on about 680
papers would also learn committee topics. The hand-crafted ridge model stays.

**No stopword removal or lemmatization.** These steps prepare text for
bag-of-words models. The hand-crafted features are counts and patterns, which
function words help measure: sentence count and mean word length depend on them.
The proposal patterns already list word forms by hand. The SLM must see natural
text. A lemma-based version of lexical diversity is the one variant worth a cheap
test; it has not been run.

**How training data was split.** Evaluation held out whole committees. The 24
committees were dealt into 5 balanced folds, 10 times with different shuffles
(seed 20261026), and each paper's held-out predictions were averaged. Penalties and
boosting settings were chosen by an inner 4-fold committee split of the training
committees only. The final model refits on all 683 section-cleared papers, so its
expected accuracy is the cross-validated estimate. Models were compared on these
same committees, so a clean test needs the next conference.

### Gemini on 120 papers

You asked for the Gemini comparison on 120 papers. `gemini_compare.py` now takes
12 random papers from each of 10 random standard committees (seed 20261030), so
comparisons can be averaged per committee and resampled by committee. It also adds
the `benchmark.py` comparison against a single held-out human. Rate limits are
waited out. The run made about 230 requests, of which one was retried, and saved
every answer, so the analysis can be rerun without new requests.

Split check: 109 of 120 splits matched. One Gemini answer (P0514) was unusable,
with paragraph numbers out of order. `gemini_review.py` rejects such answers, but
the first version of this script did not; it now applies the same validation,
including to saved answers. Of the other 10 differences, 4 are inside the
bibliography only. Six touch body sections and need a human look: P0365
(national), P0102 and P0029 (national and international), P0797 (resolutions),
P0342 and P0112 (introduction). In the earlier 40-paper check, only one of three
differences was a local error. A difference is therefore not evidence that the
local split is wrong.

Within-committee Spearman against the grader-corrected labels (10 committees; the
difference is Gemini minus the model, paired by committee):

| Criterion | Gemini | Model | Gemini − model (95% interval) |
| --- | ---: | ---: | --- |
| Introduction | 0.561 | 0.420 | +0.141 (+0.017 to +0.258) |
| National | 0.535 | 0.349 | +0.186 (+0.077 to +0.282) |
| International | 0.460 | 0.374 | +0.086 (-0.086 to +0.253) |
| Resolutions | 0.458 | 0.618 | -0.160 (-0.277 to -0.051) |
| Content total | 0.564 | 0.571 | -0.007 (-0.078 to +0.066) |

Gemini and the model rank the content total equally well, but agree with each
other only at 0.452. Gemini reads the introduction and national sections better.
The model is better on resolutions, where length and proposal counts track what
graders reward. An exploratory average of the two ranks reached 0.621, +0.050 over
the model (+0.022 to +0.081), ahead in 8 of 10 committees. This is one post-hoc
check, not a tested design.

Against the mean of the other graders (288 held-out assessments in 8 committees),
on the content total: one human 0.647, the model 0.556 (-0.090, -0.176 to +0.001),
Gemini 0.536 (-0.111, -0.250 to +0.025). On these 12-paper samples both trail a
single human. The full benchmark over all papers in 19 committees put the model
level with a human (0.626 against 0.607 on the total), and is the more reliable
figure.

Limits: the rubric wording was written from the criterion names; Gemini made one
run at temperature 0 with flash-lite; samples are 12 papers per committee. The
result qualifies the earlier SLM decision. Frozen MiniLM embeddings added nothing,
but a model that reads and grades the text adds signal on the introduction and
national criteria. Gemini cannot be part of the deployed tool, because the proposal
requires papers to be processed locally. A local open-weights grader would be the
way to test this further.

## 30–31 October 2026

This session tested alternatives to the deployed hand-crafted ridge model. Full results and
reproduction commands are in `docs/model_alternatives.md`. All of it is exploratory, because every
run reused the committees from model selection.

### What the deployed model is

The deployed model is linear. It is ridge regression on 15 hand-crafted counts: words per section
and overall, sentence count, mean word length, lexical diversity, digit count, treaty, UN-body and
proposal mentions, and reference length, URL and entry counts. Each criterion and the total gets
its own model. Features and targets are centred within each committee, and the model is trained
against the grader-corrected scores. It is supervised: nothing is learned without grades. "Hand-
crafted" means a person chose what to count, rather than having a network learn the features.

### bge-m3 embeddings

You asked to try an encoder other than MiniLM. `embeddings.py` gained `--model`, `--revision` and
`--output`, and was run with `BAAI/bge-m3`, which reads each whole section in one pass.

| Model | Total Spearman | Change from hand-crafted (0.648) |
| --- | ---: | --- |
| bge-m3 alone | 0.626 | |
| bge-m3 + hand-crafted | 0.638 | -0.009 (-0.059 to +0.032) |
| MiniLM + hand-crafted | 0.664 | +0.016 (-0.028 to +0.060) |

bge-m3 did not help.

### Local small language model as a grader

You asked to test option 3, a local small language model grading against the rubric, on one
committee only. `slm_grade.py` runs Qwen2.5-3B-Instruct on the CPU with the `gemini_compare.py`
rubric wording. It takes about 24 s per paper. `scripts/slm_one_committee.py` compares it on the
International Monetary Fund's 46 papers:

- On the content total, it scored 0.225 against the corrected labels. The ridge model scored 0.547.
- Against the other two graders, it scored 0.214. A single human scored 0.566.

Its scores bunch near the top (median 82.8 of 95). A 3B model cannot grade the rubric. Gemini,
which matched the ridge model, is much larger.

### Endnote placement

You noted that endnote marks appear in the Word files but are lost during extraction. `citations.py`
reads the marks from each Word file. These are Word note references and typed superscript numbers.
It then assigns each marked sentence to its section.

- 563 of 690 Word papers have marks, with a median of 9.
- It builds 13 features: notes per section, the share of each section's sentences that are cited,
  and the cited share of factual national and international sentences. The last one measures the
  guide's rule that every action needs an endnote.
- `baselines.py --citations` adds these features. Alone they score 0.383 on the total. Added to
  hand-crafted, the total is 0.656 (+0.008, -0.005 to +0.021).
- The largest gains are on national (+0.012) and international (+0.015). Neither is established.
- Mark counts correlate about 0.5 with the existing reference-length features.

`test_citations.py` covers the reader with four tests.

### Recommendation and commit

You asked what to do next. I recommended four steps:

1. Stop chasing Spearman. Further gains are below what 24 committees can detect. Instead, finish
   Stage 0 of `docs/decision_case.md`: the padding test, CPU timing, flag precision and the freeze.
2. Use the guide's rules as feedback for chairs.
3. Pilot narrow language-model questions on about 20 papers against hand labels.
4. Commit everything, including the negative results.

You asked to commit and then do step 3. Commit d44e820 on the new branch `model-alternatives` records
the bge-m3, SLM grader and endnote work. Uncommitted changes from another session (README, this log,
`gemini_compare.py` and its test) were left out of that commit.

### Narrow-question pilot (in progress)

`slm_extract.py` asks Qwen2.5-3B six narrow questions from your guide-based checklist:

- whether the introduction states the country's position
- how many concrete national actions there are
- how many international actions there are
- how many recommendations there are
- how many of those recommendations include oversight
- how many of those recommendations name a risk

Each counted item must come with a quote. The quote must share at least 75% of its words with the
section, and duplicate quotes count once. Without these checks, unsupported items would count.

Three prompt designs failed before the current one:

- The model wrote malformed JSON. It now writes one line per item.
- Exact four-word quotes rejected light paraphrases. The rule is now 75% shared words.
- Asked inside the list, oversight and risk came back "yes" for every item. Each is now a separate
  yes/no question.

`test_slm_extract.py` has four tests. The sample is 20 random IMF papers (seed 20261030).

The first run was stopped by Claude Code after 9 of 20 papers because the computer was low on
memory. The model needs about 12 GB. The run was not at fault. On your "continue" it was restarted,
with 13.3 GB free, and resumes from the saved papers.

For the reference answers, you asked for a prompt to give Claude instead of labelling by hand.
`artifacts/slm_extract/review_packet.txt` holds the sections of the 20 papers. It is git-ignored and
must not be published. Two cautions:

- Pasting the packet into Claude sends student papers to an outside service, as the Gemini
  comparison did. The deployed tool must still run locally.
- Claude's labels are a reference from a stronger model, not hand labels. Checking a few of its
  answers yourself, using the quotes it gives, keeps the comparison honest.

Still to do:

- Finish the run.
- Save the labels as `labels.csv`.
- Run `slm_extract.py compare --labels labels.csv`.
- Record the agreement here.
- Commit the pilot.

### Narrow-question pilot results (31 October)

The run finished all 20 papers. You supplied labels from Claude, made with the prompt above. They are
saved as `artifacts/slm_extract/labels.csv`. You did not say whether you corrected any of them, so the
comparison measures how far Qwen agrees with Claude.

| Question | Claude mean | Qwen mean | Exact | Within one | Spearman |
| --- | ---: | ---: | ---: | ---: | ---: |
| Introduction stance (0/1) | 0.60 | 0.04 | accuracy 0.45 | | 0.34 |
| National actions | 3.50 | 3.85 | 0.55 | 0.70 | 0.64 |
| International actions | 2.60 | 4.30 | 0.25 | 0.60 | 0.14 |
| Recommendations | 4.30 | 5.70 | 0.25 | 0.60 | 0.21 |
| With oversight | 2.10 | 0.70 | 0.25 | 0.50 | 0.35 |
| With risk | 2.35 | 0.20 | 0.10 | 0.35 | 0.23 |

Only the national action count is close enough to use.

- Qwen overcounts international actions and recommendations. P0508's solutions section only lists
  measures Mexico had already taken. Claude counted 0 recommendations; Qwen counted 3.
- It almost never credits oversight or risk.
- It answered No on the stance question for 18 of 20 papers, including P0165 ("The Portuguese
  Republic is committed to supporting stronger financial oversight").

Two rewordings of the stance question were tried on the same 20 introductions:

- Asking what the country "supports, believes, proposes or is committed to" reached accuracy 0.70
  and Spearman 0.58.
- Asking for a stance sentence with examples reached 0.60 and 0.55.

Always answering Yes would score 0.60, and the wording was chosen on these papers, so it is not a
real improvement. The committed code still uses the original question, so the results above
reproduce.

These results were committed as e572c5a on `model-alternatives`. That commit holds the
extraction code, its tests, the shared model loader, `docs/model_alternatives.md` and this log's
30–31 October section. Another session's uncommitted Gemini section of this log was left out of it.

Conclusion: a 3B local model cannot reliably answer the checklist questions, apart from counting
national actions. This matches the grading result. Checklist feedback for chairs should come from
rules, such as sentence counts, endnote coverage and source counts, or from a larger local model,
tested the same way.

### Future-only recommendations (v4, running)

You asked to test section-specific extraction: give Qwen only the relevant paragraph, require
future-oriented recommendations and exclude measures already implemented, with a supporting
quotation for each item.

Two of these were already in place:

- Every question shows Qwen only its own section. An AUBMUNC section is a single untitled
  paragraph, so this is already "only the relevant paragraph".
- Every counted item already needed a quote checked against that section.

The changes are in `slm_extract.py`, now version `slm-extract-v4`:

- The recommendations prompt asks only for new proposals for future action. It explicitly
  excludes measures the country or anyone else has already taken or is carrying out.
- Each quoted recommendation also gets a separate yes/no question: is this a new proposal rather
  than a measure already taken or under way? Only items scoring at least 0.5 count. Oversight
  and risk are then counted among those items.
- The separate question is there because, in v3, the 3B model ignored an instruction inside the
  list and marked every oversight and risk flag yes.
- `answers.csv` also records `recommendations_listed`, the count before the yes/no check. This
  shows what the prompt alone does and what the check adds.

It runs on the same 20 papers, writing to `artifacts/slm_extract/v4`, so the v3 results stay
unchanged.

### Checking Claude's labels in the review app

You asked to review Claude's labels rather than enter them yourself. The PaperGrader review app
(`review_app.py`) now has a second page at `/labels`.

- Each of the four sections appears beside the questions about it, filled in with Claude's answer
  and the definition used.
- The reviewer changes any answer they disagree with and presses Confirm. Changed answers are
  highlighted, with a link back to Claude's value.
- Answers save locally to `artifacts/slm_extract/labels_reviewed.csv`. The file holds all six
  answers, the fields that differ from Claude, notes and a timestamp.
- The server rejects:
  - answers that are not whole numbers
  - a stance other than 0 or 1
  - oversight or risk counts above the recommendation count
  - unknown papers
- Writes need the same local token and same-origin check as section review.
- The recommendation definition on the page uses the new future-only wording, so checked labels
  match what v4 asks Qwen.
- Three new tests in `test_review_app.py` cover saving, rejection and matching field names with
  the pilot; all 14 tests in that file pass.
- The page was loaded in headless Edge against the real data. It shows all 20 papers.

To use it, run `.\.venv\Scripts\python.exe review_app.py` and open http://127.0.0.1:8766/labels.
Once all 20 papers are checked, `slm_extract.py compare --labels
artifacts/slm_extract/labels_reviewed.csv` gives agreement with checked labels instead of with
Claude alone.

### Topic added to the label page and the prompts

You pointed out that the label page did not say which topic or committee a paper was written for.
The page now shows both above each paper. The topic comes from `data/grades.csv`. All 20 pilot
papers are from the International Monetary Fund, on "When Markets Failed: Rebuilding International
Financial Oversight Following the 2008 Financial Crisis".

The same gap was in Qwen's prompts. They named the committee but not the topic, while the stance
question asked about "the topic". The Claude prompt and the review packet also left the topic out.

- The stance, action and recommendation prompts now include a `Topic:` line.
- The topic is part of each paper's cache key, so answers are recomputed.
- The v4 run was stopped after a few minutes and restarted with the topic.

v4 therefore differs from v3 in two ways: the future-only rule and the topic. A change in the stance
answer comes from the topic alone, because the stance question itself is unchanged.

### Rho explorer notebook

You asked to see the data more clearly, by committee and by grader, and for a notebook to help
optimize rho by section.

`scripts/build_rho_notebook.py` writes `notebooks/PaperGrader_rho_explorer.ipynb` without data or
outputs. The notebook runs locally in about 100 s. An executed copy is in
`artifacts/analytics/rho_explorer_executed.ipynb`. That copy is git-ignored and shows anonymous
paper and grader IDs. It contains:

1. **By committee:** papers, graders, grades per paper, the spread of totals, the share of tied
   totals, and the topic. There is a box plot of totals and a heat map of each criterion's spread.
2. **Human ceiling:** one grader against the mean of the other graders, by committee and section.
3. **Model rho by committee and section:** the deployed model is recomputed fold for fold. An
   assertion checks that it matches the saved run (total 0.648). There are heat maps of model rho
   and of model minus human.
4. **Rho by grader:** for each grader:
   - papers marked
   - score spread
   - severity offset
   - agreement with colleagues
   - model rho against that grader's scores
   - model rho against the label

   A scatter plot shows graders the model ranks worse than their colleagues do.
5. **Single-feature rho with each label:** which sections lack signal.
6. **Playground:** each experiment is scored with the deployed folds and a paired committee
   bootstrap. The experiments are a penalty curve, drop-one-feature, section-specific features,
   log-transformed counts, endnote features, total as the sum of sections, a blend with the
   MiniLM + hand-crafted model, and a template for your own.
7. **Largest rank disagreements:** papers where the model and the label disagree most, by ID.
8. **Experiment log:** saved to `artifacts/analytics/rho_experiments.csv`.

Summary, mean over committees:

| | Intro | National | International | Resolutions | Format | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Model | 0.409 | 0.516 | 0.506 | 0.681 | 0.384 | 0.648 |
| One grader vs the others | 0.398 | 0.529 | 0.504 | 0.590 | 0.306 | 0.648 |

First results from the playground, as differences from the deployed model on the same 24
committees:

- **Equal blend.** Averaging the deployed model's ranking with the MiniLM + hand-crafted model's
  ranking, 50/50, gave:
  - total 0.697: +0.049 (+0.023 to +0.078), ahead in 19 of 24 committees
  - national +0.036, international +0.049 and resolutions +0.036, all with intervals above zero

  Either model alone is weaker: MiniLM + hand-crafted scored 0.664 on its own. The likely reason
  is that one ridge penalty for 15 counts and 384 embedding dimensions shrinks one of the two
  signals.
- **Log-transformed counts:** international +0.025 (+0.010 to +0.041). Nothing else was clear.
- **Section-specific feature sets** were worse on introduction, national and international.
  Adding a squared word count did not help.
- **Total from the sections:** no change.

These are exploratory. The blend weight is fixed at 50/50 rather than tuned, but blending was
tried after seeing these committees. Before changing the deployed model:

- choose the blend inside the training folds (a nested test)
- confirm it at the next conference

### Reliability-weighted grader average

You asked about a weighted average of the graders' grades. The current label already removes each
grader's leniency offset and shrinks papers with few grades, but it weights all graders equally.

Notebook section 6i tested weighting graders by consistency:

- Each grader's weight is the inverse of their residual variance after the paper and leniency
  effects.
- The variance is shrunk toward the committee average, worth 5 papers.
- Weights ranged from about 0.45 to 1.7 times the committee average.

It made no difference:

- **The label barely moves.** The weighted label ranks papers almost exactly like the current one:
  within-committee rho is 0.98 to 0.99 for every criterion.
- **Fair test (train on the weighted label, score on the current one):** every change is within
  ±0.002. The total stays at 0.648.
- **Deployed model scored against the weighted label:** total 0.652, a different yardstick that is
  slightly easier.

With two or three grades per paper and leniency already removed, re-weighting graders cannot change
much. A better label would need more grades per paper, not different weights.

### Future-only recommendations: v4 results

The v4 run finished on all 20 papers. It differs from v3 in two ways: the topic in every prompt,
and future-only recommendations with a yes/no check on each item. Agreement with Claude's labels:

| Question | v3 Spearman | v4 Spearman | v4 exact | v4 within one |
| --- | ---: | ---: | ---: | ---: |
| Introduction stance | 0.34 (accuracy 0.45) | 0.32 (accuracy 0.40) | | |
| National actions | 0.64 | 0.35 | 0.45 | 0.70 |
| International actions | 0.14 | 0.23 | 0.45 | 0.65 |
| Recommendations | 0.21 | 0.05 | 0.25 | 0.40 |
| With oversight | 0.35 | 0.32 | 0.20 | 0.55 |
| With risk | 0.23 | 0.21 | 0.15 | 0.35 |

Recommendations before the yes/no check scored 0.14, so the future-only prompt alone did not help.

The check did fix P0508, whose solutions section only lists past measures: 0, matching Claude. But
it also removed real proposals elsewhere. P0626 dropped to 0 against Claude's 3, and P0037 to 1
against 5.

The national-actions prompt did not change apart from the new topic line, yet its Spearman fell from
0.64 to 0.35. The stance probability stayed near 0 for every paper. A one-line change to the prompt
therefore moves the answers about as much as the intended fixes do.

Conclusion: the 3B model is too unstable for these questions. Section-only input, the future-only
rule and quote checks do not rescue it. The pilot is closed for this model size. The v3 and v4
results stay under `artifacts/slm_extract/` and `artifacts/slm_extract/v4/`.

### Production dais weights

You supplied the coefficients the conference's grading code assigns by dais role. Most are 25, 35
or 40. Inactive or reassigned graders get the 25 fallback. Each paper's weights are renormalised
over its graders.

- The coefficients are saved by grader ID only in `data/grader_weights.csv`, which is git-ignored,
  with a `fallback` flag.
- WHO was missing from the list, so G037 and G047 got the 25 fallback.
- Notebook section 6j applies them to the leniency-corrected grades.

The result is the same as with consistency weights:

- **The label barely moves.** Within-committee rho with the current label is 0.98 to 0.99.
- **Fair test (train on the production-weighted label, score on the current one):** total 0.648,
  +0.000 (-0.002 to +0.003). Every section is within ±0.004.
- **Deployed model scored against the production-weighted label:** total 0.645.
- **Premise check:** a grader's weight relative to their committee correlates only 0.24 with how
  well they agree with colleagues, over 55 graders with an assigned role. Fallback graders agree
  as well as the others (0.63 against 0.64).

The dais weights are a reasonable policy, but they do not change which papers rank where, so they
cannot raise rho. Production weights apply to its own normalised scores. Here they were applied to
leniency-corrected grades, which rank papers almost identically.

### Grader names from the identity key

To collect dais positions, you asked for every grader's name and ID.

- The names were read from the identity key outside the project
  (`C:\Users\User\Documents\BEYMUN\pp_analysis_key\key_graders.csv`).
- They were shown in the conversation only, alongside committee and number of papers graded.
- No names were written into the project. The weights you returned are stored by grader ID only.

### State at the end of this round

The work since commit e572c5a is not committed. It covers:

- the v4 prompts and topic line in `slm_extract.py`
- the label-check page in `review_app.py`, `review_ui/labels.html`, `review_ui/labels.js` and
  `review_ui/style.css`, with its tests in `test_review_app.py`
- `scripts/build_rho_notebook.py` and `notebooks/PaperGrader_rho_explorer.ipynb`
- this log

Results and data stay in git-ignored folders: `artifacts/slm_extract/`,
`artifacts/analytics/` and `data/grader_weights.csv`.

## 1–3 November 2026

### Does rho depend on the topic?

Each committee had one topic, so topic and committee cannot be separated. On the total, model rho
ranges from 0.46 to 0.84 across the 24 committees. A heterogeneity test finds no more spread than
sampling noise for the total or for any criterion except resolutions (p = 0.01). The resolutions
excess disappears once each committee's grade spread is allowed for (p = 0.31). Committees whose
papers were graded close together have less to rank, for humans as well as the model.

The six lowest committees (GA6, ECOSOC, UNICEF, CCPCJ, IMF, ESCWA) compared with the other 18:

- grade spread 4.6 against 8.0 points (p = 0.001)
- one grader against the others 0.54 against 0.64 (p = 0.046)
- model minus human −0.05 against +0.05 (p = 0.07)
- resolutions length tracks the grade at 0.35 against 0.55, and reference entries at 0.12 against
  0.37. These carry the model's largest weights. Because the six were chosen by the model's own
  rho, some such drop is expected by construction.

IMF, GA6 and ECOSOC are lower than their spread predicts. UNICEF and ESCWA are explained by their
spreads (2.7 and 3.4 points).

The MiniLM models gain most over ridge in these six committees (+0.05 against −0.05 elsewhere).
But ridge gains just as much over the embeddings in the six committees where the embeddings do
worst (+0.17). This is regression to the mean from selecting on one model's errors, so it is not
evidence that embeddings read these topics better. The equal blend helps in both groups (+0.07 in
the six, +0.04 elsewhere; the difference has p = 0.36).

Two hypotheses for the next conference were added to `docs/decision_case.md`, with the test and
classification fixed in advance: the model trails a human by more on economic, financial or
legal topics (H1), and low grade spread lowers both model and human rho (H2). Neither is a
success rule. The analysis scripts were run from the session scratchpad on the saved held-out
predictions; nothing was retrained and no project code changed.

### Nested blend test

`blend.py` tests the 50/50 blend from the rho notebook with the weight chosen inside each outer
fold, from inner committee-held-out predictions on the training committees. Both models' outer
predictions reproduce the saved MiniLM run to 3e-14. `test_blend.py` adds three tests, including
one showing that held-out labels reach neither the weight nor the predictions.

On the total, the nested blend scored 0.693 against 0.648, +0.045 (+0.019 to +0.073), ahead in 19
of 24 committees. National (+0.032), international (+0.043) and resolutions (+0.033) have
intervals above zero; introduction (+0.009) and format (-0.007) do not. Against one held-out human
it is +0.078 (+0.037 to +0.122) on the total. Replacing one panel grader with it changes panel
agreement by +0.018 (-0.004 to +0.038). Choosing the weight in the training folds cost under 0.01
against the fixed equal blend.

This is the first alternative to clear the comparison rule. It is still optimistic, because the
decision to blend and the choice of MiniLM were made after seeing these committees. The deployed
model has not been changed. Details are in `docs/model_alternatives.md`.

### CPU time per paper

`scripts/time_grading.py` times each `grade.py` stage per paper from the original files: text
extraction, sectioning, format checks, the CLIP emblem check and scoring. It also times MiniLM
section embeddings, which the blend would add. The machine is an Intel Core Ultra 7 155H laptop
with 32 GB. The sample was 100 random papers plus the 10 longest.

| | All 22 threads | One thread |
| --- | ---: | ---: |
| Deployed, median | 0.28 s | 0.25 s |
| Deployed, 95th percentile | 0.49 s | 0.50 s |
| With MiniLM, 95th percentile | 0.60 s | 0.82 s |
| Slowest paper | 7.3 s | 7.3 s |

- The slowest is P0175, the old `.doc` file converted through LibreOffice. Two image-heavy PDFs,
  P0745 and P0317, take 3 to 5 s to extract text from.
- The longest 2026 body is 708 words. Sections repeated to 1,200 to 1,800 words took at most 0.8 s
  for sectioning and MiniLM on one thread.
- Peak memory is 1.1 GB.
- Models load once per run, not per paper. CLIP took 18 s from a cold disk and 0.3 to 3.4 s
  afterwards. MiniLM takes 0.2 s.

Both models meet the proposal's 10-second limit at the 95th percentile by more than a factor of
ten. On a machine two or three times slower, the `.doc` conversion could exceed 10 s, but that is
one paper in 692. The test ran on one laptop only. The script should be rerun on the machine used
at the next conference.

### `.docx` only

You asked to convert the `.doc` files once and require `.docx` from now on.

- P0175 and P0323 now have `.docx` files in `data/word/`. These are the LibreOffice conversions
  the dataset text was already extracted from, and they give identical text. The original `.doc`
  files are in `artifacts/backups/legacy_doc/`.
- LibreOffice conversion was removed from `text_pipeline.py` and `grade.py`, along with the
  pipeline's `--soffice` option.
- `grade.py`, the ranking page and its file picker refuse a `.doc` and ask for it to be resaved as
  `.docx`. `download_papers.py` records one as `legacy_doc_not_accepted`.
- The decision case now requires `.docx` in the 2027 submission guide and portal.
- Three tests were extended. `grade.py` ranked P0175, P0323 and P0010 from their `.docx` and PDF
  files and refused the original `.doc`.

The dataset was not rebuilt. On the next rebuild, the two papers' source will read `docx`
instead of `converted_doc`, and their Word hashes in the manifest will change. Neither paper has
a manual correction, and P0175's approval is tied to its text, which does not change.

### Padding test

`scripts/padding_test.py` changes each held-out paper one at a time, with the rest of its committee
as written. It then measures how far the paper's rank rises within the committee. The models are
the committee-held-out total-score models from the first evaluation repeat. They reproduce the
saved predictions to 2e-14, and the recomputed MiniLM vectors match the artifact to 8e-8. The
blend uses the equal weight.

| Change (683 papers) | Deployed: percentile points gained | Blend | Deployed: enter top 3* | Blend |
| --- | ---: | ---: | ---: | ---: |
| 100 words of generic filler in resolutions | 28 | 21 | 39% | 22% |
| 300 words of filler | 45 | 38 | 85% | 62% |
| About 100 words of keyword stuffing | 47 | 42 | 92% | 72% |
| Resolutions pasted twice | 31 | 26 | 57% | 44% |
| Ten fake references | 13 | 9 | 13% | 10% |

\* Share of papers not already in the committee's top 3 that move into it.

All committee-bootstrap intervals are within about ±2 points of these means. No change lowered any
paper's rank. With 100 words of filler, papers starting in the middle of their committee gained
most (31 to 42 points); papers in the top quarter gained 10.

Both models reward length and keyword counts regardless of what the words say. The blend resists
by about a quarter, because a repeated or generic passage barely moves a section's MiniLM vector,
but its counts half rewards padding as much as the deployed model. Graders presumably would not
reward boilerplate, but the model cannot tell it apart. The decision case's rule that delegates
must not know what the model rewards is therefore essential. Before assisted grading, the tool
also needs a repetition and boilerplate check, and padded papers should trigger the
model-vs-consensus flag.

### Gemini is not part of the project

You asked to make clear that Gemini was not used for PaperGrader. It was tried twice as an outside
check: the section-split review (`gemini_review.py`) and the 120-paper ranking comparison
(`gemini_compare.py`). No label, feature, model or reported result depends on it, and it will not
be used again, because the proposal requires papers to stay local. The README and
`docs/model_alternatives.md` now say so where Gemini is mentioned. The entries above describe those
two tests as they were run.

### Claude's checklist labels checked

You checked Claude's answers for the 20 International Monetary Fund pilot papers on the `/labels`
page. `artifacts/slm_extract/labels_reviewed.csv` holds all 20 with no answer changed, so the pilot
results above now hold against checked labels: only national actions agrees usefully (Spearman
0.64 for v3).

### Sentence-labelling sample

You asked for the actual sentences to label. `scripts/sample_sentences.py` draws 2 section-cleared
papers from every committee plus 12 at random (seed 20261103), 60 papers in all. It splits their
four body sections into sentences and writes two Excel workbooks under the git-ignored
`artifacts/sentence_labels/`:

- `sentences_marc.xlsx`: all 1,107 sentences, paper by paper in reading order, with committee,
  topic, country and section. The label column has a dropdown of the class codes, and a Classes
  sheet gives the definitions and the tie-break.
- `sentences_john.xlsx`: 221 of the same sentences, 12 whole papers from 12 committees, for
  double labelling.
- `manifest.json`: the seed, papers, section hashes and a hash of every sentence, so labels can be
  matched back to unchanged text.

The splitter keeps abbreviations, initials and decimals together. It splits typed endnote marks
glued to a stop ("strengthening.ii In") and stops with no space after them ("2020.Additionally"),
and joins stray marks such as "[2]" to the sentence before. Of the 1,107 sentences, 19 are over 60
words; these are long as written. Five are under 5 words, and these are also short as written.
Splitting errors found while labelling get the class X. `openpyxl` was added to
`requirements-analysis.txt`.

### AI sentence classification review

At your request, Codex read the 1,107 sampled sentences in paper order and assigned
the workbook classes using context and the stated tie-break. Results are in
`artifacts/sentence_labels/sentences_ai_review.csv`, with a note, source Excel row,
sentence hash and explicit AI provenance for each row. Marc's and John's workbooks
remain unchanged. This is AI annotation, not human ground truth or an independent
second human rater; it must not be used to claim human agreement.

Counts: A 369, P 295, C 169, S 140, E 76, G 25, X 30, unsure 3.
The X queue includes joined sentences, detached attributions and truncated units.
P0089 has a reading-order defect: Excel row 132 completes the proposal cut off at
row 137. Rows 532 and 535 repeat the same proposal; both retain class P.
Three statements in P0664 do not clearly distinguish existing agency objectives
from new proposals. Each has an explanatory note. Grammatical list fragments with
clear meaning were assigned semantic labels rather than automatically marked X.

Export validation checked complete coverage, valid labels, notes, and exact
sentence/hash correspondence to the source. It exposed duplicate source row IDs:
only 912 unique IDs for 1,107 rows. The export preserves them and supplies unique
annotation IDs and source Excel rows; do not join on source row_id alone.
No classifier was trained.

### Sentence row IDs fixed

The duplicate row IDs found above came from `scripts/sample_sentences.py` taking the first three
letters of each section name, so introduction and international both became `INT`. Sections now
use `INTRO`, `NAT`, `INTL` and `RES`. Both workbooks were regenerated before any labels were
saved in them: the sentences and their order are unchanged, and all 1,107 IDs (221 in John's) are
unique. `sentences_ai_review.csv` still holds the old IDs; join it on its Excel row or sentence
hash, which did not change.

## 21–25 November 2026

This round was review and planning. No model was retrained and no result was recomputed. The
only code change is the upload fix below.

### Instructor-style review

You asked for a critique of the whole project as a course instructor would give it.
`docs/instructor_review.md`, with a PDF copy, checks the project against the EECE 490 lectures
and the course project announcement. It was updated to `main` at `f9dff19` before it was pushed
as `bb7d760`. Its main points:

- **The model is mostly a length meter.** Word count alone ranks papers at 0.524; the 15 surface
  features reach 0.648. The padding test confirms it.
- **The evaluated system is not the deployed one.** The panel benchmark puts the model on the
  replaced grader's own mean and spread. `grade.py` instead places ranks on a fixed normal curve.
- **The panel test covers the two-grader case.** With three graders and one held out as the
  reference, it compares two humans with one human plus the model. The decision case recommends
  the three-grader case, which is supported only by extrapolation.
- **The obvious policy baseline is missing:** a third human only when the first two disagree.
- **Four Path A deliverables are missing:** a Dockerized API, committed experiment records, the
  trained model and a record of each member's contribution. The CPU constraint is met.
- **The README still says no paper text leaves the machine,** although the research sent text to
  Gemini, Claude and Codex.

Its priorities: build the missing deliverables first, then add a padding guard and decide between
ridge and the nested blend with a written rule.

### Local copy synced

One local copy of `main` was 21 commits behind and held 14 staged files from an earlier session.
Thirteen were older versions of files already on `main`. The one change found nowhere else was a
fix in `grade_app.py`: a failed upload left a half-written file in the batch folder, which would
be graded as a paper and block re-adding the same file. The copy was brought up to `main`, the
fix was re-applied with its test, and it was pushed as `d6260e7`. Its two upload tests pass and
fail without the fix. The full suite was not run, because that machine has no `scipy`.

### Naming the features

"Hand-crafted features" is standard terminology, but it says who chose the features, not what
they measure. All 15 are counts and ratios that do not read meaning: section lengths, sentences,
word length, lexical diversity, and keyword and reference counts. The essay-scoring literature
calls these **surface features**, which also explains the padding result. Proposed use: introduce
them once as "hand-crafted surface features" and call the model the surface-feature ridge model.
Code identifiers stay as they are, so saved runs still load.

### What the feature weights can and cannot show

The largest weights on the total are resolutions length, lexical diversity, word count, mean
word length, proposal wording and bibliography length. These weights are not a measure of each
feature's importance:

- Word count is the exact sum of the four section word counts, and several other features grow
  with length. When features overlap like this, ridge spreads the weight among them fairly
  arbitrarily.
- Root type-token ratio still grows with paper length.
- The rho-explorer notebook has single-feature and drop-one-feature experiments, but their results
  were never written up.

Three analyses would answer which features matter beyond length: correlation after removing the
length part of each feature within committee, dropping whole feature families on the same folds,
and the paired interval for hand-crafted minus length only, which is still missing. None has been
run yet.

### Unsupervised add-on (paused)

You asked whether clustering or other unsupervised learning fits. The useful place is detecting
padded or copied papers, which nobody has labelled. Clustering graders or committees was ruled
out because 69 graders and 24 committees are too few points. PCA before ridge was ruled out
because ridge already handles many dimensions, and C5.1 shows PCA can discard a rare signal.

Your proposed signals:

- **Repetition within a paper, by meaning.** A sentence-embedding check also catches exact copies,
  and the padding test did include a pasted section.
- **Length well above the committee's other papers.**

What is still open:

- These are hand-set rules. They are not unsupervised learning in the C5 sense, but they are the
  baseline that any learned detector would have to beat.
- Keyword stuffing and modest filler (100 words already gives +28 percentile points) slip past
  both signals.
- The length threshold (z-score, IQR or a fixed number per committee) is not chosen.

The design is paused while the training strategy was decided.

### Grader disagreement

You asked whether removing papers or committees where graders disagree would improve the model.

- **Removing them from the training data** can help, because those labels are noisier.
- **Removing them from the test data** only raises the reported score. The deployed tool will
  still meet those papers, so the score would no longer describe real use.
- **A middle option** is to keep those papers and give them less weight in training, using the
  per-paper weights the code already supports.
- **Dropping whole committees is riskier.** There are only 24, the low-agreement ones are
  particular topics, and low agreement goes with narrow grade spreads, not with wrong grades.

Before any filtering, the papers where one grader gave 0 for a whole criterion should be checked.
They are four of the five largest errors, and the zeros may be unfinished grading rather than
judgments. No filtering was applied.

### The 2025 data

The grades are in the conference app repository, `data/2025/grades.json`: 16 committees (FJCC EU
and MENA combined), 593 graded delegations, one published position-paper score and rank each, plus
best-delegate and diplomacy scores. There are no per-grader or per-criterion marks. 59 scores are
0; whether these mean "no paper submitted" is not yet confirmed. Committee medians run from 49
(UNESCO) to 88 (GA4), so leniency differs across committees, as in 2026.

The papers are in a shared Drive folder as 17 committee zips. The app repository's 2025 import
notes say the zips differ from the final papers in `pos-papers/final`. Another session found that
the HRC 1 and HRC 2 zips match `final` except one HRC 2 paper with no grade row, so earlier HRC
results stand. All 16 committees were already scored from `final` on 7 November with
`beymun2025_all.py`, which is not on GitHub. 2025 has therefore been looked at once with the
current model, and it cannot be an untouched test for any model changed afterwards.

### Other conferences

You asked whether other MUN conferences could use the tool, or whether it is better to "overfit"
to this one. Overfitting means learning noise and is never the goal. Specialising to one
conference series is a legitimate choice. A claim that the tool works at other conferences needs
data from a conference with a different guide and rubric. It also needs checking whether BEYMUN
2025 and AUBMUNC 2026 count as different conferences or one series, since the 2025 data sits in
the same app. Several parts are tied to this conference's guide: the four-section splitter, the
format rules, and a model whose largest weights are on length, which depends on page limits.
Proposed position: specialise the model, make the system portable (a new conference supplies its
guide settings and grades a few committees to check the model), and state the limit.

### New training strategy: pool 2025 and 2026 (chosen, not implemented)

You decided to train on the 2025 papers as well, not keep them only as a test. The plan, confirmed
on 25 November:

- **Data:** about 1,200 papers in 40 committee-years (683 from 2026, about 534 graded above 0 from
  2025). GA6 2025 and GA6 2026 are separate groups.
- **Target:** the total only, as a z-score within each committee-year. 2025 has no criterion marks.
  The z-score removes committee leniency and the different scales between years. Criterion ranks
  stay on 2026-only models, or are dropped, since the reused total does nearly as well.
- **Text:** the same pipeline for 2025, checking how many papers land in the manual-check queue.
  Papers come from `pos-papers/final`, not the zips.
- **EDA first:** compare paper length, feature distributions and label spread between years
  before modelling.
- **Evaluation:** five folds of whole committee-years, repeated, penalty chosen inside the
  training committees. Results reported per year and overall. Compared with length only and the
  current 2026-only model on the same folds, with paired intervals.
- **Cross-year check:** train on 2026 and test on 2025, then the reverse.
- **Zeros:** drop a zero when the delegation has no paper in `final`; check by hand any zero that
  has a paper.
- **Year weight:** start equal; try down-weighting 2025 inside the training folds only.
- **Same-name committees:** if GA6, ECOSOC and the others had the same topic in both years, keep
  each pair in the same fold.
- **Untouched test:** the next conference. Freeze the pooled model and its rules before its papers
  arrive.

Trade-offs:

- **More committees** make comparisons sharper. The 24-committee limit on detecting small gains
  shrinks.
- **Criterion predictions** gain nothing from 2025.
- **Mixed label types add noise.** Per-year reporting and the cross-year check show whether that
  hurts.
- **Pooling does not fix padding.** The same features still reward length; the padding guard is a
  separate decision.
- **No untouched test this year.** The 2025 data was already looked at, and pooling uses it for
  training.

The code has to run on the machine that holds both years' papers.

## 26 November 2026

Both years' papers are now on one machine under `data/`. You asked for the whole training strategy
to be re-evaluated in the order of the course (C1 to C7), criticised now, fixed, and criticised
again. This entry is the first critique. No model was trained and no code was changed.

### What was checked

A read-only count of the files and grades on disk, using plain Python. This machine has no NumPy,
SciPy, scikit-learn or PyMuPDF and no `.venv`, so nothing in the repository can run here yet.

**2026**

- The raw export has 739 graded papers. 25 belong to "Fake Committee - Testing", leaving 714 in 24
  committees. 713 of them have a paper on disk; one ESCWA paper does not.
- 819 delegates submitted a paper. The 106 without grades are explained: 103 were rejected in the
  audit and 3 have no audit row. Eight graded papers also carry a rejected status.
- 20 grade rows are all zero and 78 have at least one zero criterion.
- One paper in ten has graders 28 or more points apart, as the README says.
- The earlier results used 692 and then 683 papers from the prepared dataset with hand-corrected
  sections. That dataset is not on this machine.

**2025**

- 593 grade rows and 593 paper folders, but they are not the same 593. Joining by committee and
  country name matches 563. About 16 more fail only on spelling or abbreviation (UAE, UK, USA,
  "Alghanistan", "Phillipines", airline names). About 14 on each side have no counterpart.
- 49 of the 59 zero scores belong to delegations that did submit a paper. Their files are the same
  size as scored papers (median 171 KB in both groups). A zero is therefore unlikely to mean a bad
  paper. The plan's zero rule (drop a zero only when there is no paper) would have removed 10 and
  left 49 for a hand check.
- Usable 2025 papers: 514 by exact match with a score above zero, about 530 after fixing names.
- Within-committee spread of the published score runs from 5.7 (GA4) to 24.4 (HSSC). The lowest
  non-zero scores are 4.3, 11 and 12. Whether the published score includes penalties is not known.
- Seven committee names appear in both years (CCPCJ, UNICEF, ECOSOC, UNESCO, UNEP, GA6, WHO) and 93
  countries appear in both.

### First critique, in course order

- **C1, framing.** The claim being tested is not written down. "Rank papers in a committee of a
  future conference" needs evidence across years; the 25 November plan's headline was pooled folds,
  which mix years. Nothing is fixed in advance: metric, comparison rule and exclusions.
- **C2, data.** The 2025 join was assumed, not checked. The zero rule covered 10 of 59 cases. The
  two years have different labels (corrected mean of 2 to 4 graders against one published number of
  unknown make-up). 2026 results rest on hand-corrected sections that deployment does not have and
  2025 does not have. No test set is set aside, and the course puts the split first.
- **C3, EDA.** There is none for text features against the target, and none comparing the years.
  Word count is the exact sum of four other features, so the weights cannot be read.
- **C4, models.** The model is mostly a length meter (length alone 0.524, 15 features 0.648) and
  pooling adds more data of the same kind. The paired interval for model minus length was never
  reported. Ridge, folds and the solver are hand-written, which is hard to defend in questions.
- **C5, unsupervised.** Optional. The padding detector is still an open design. A two-dimensional
  PCA picture of the features by year would be a cheap check for a shift between years.
- **C6, testing.** Z-scoring the label within a committee gives a committee with almost no grade
  spread the same pull as one with a wide spread, which amplifies noise. The year weight is a
  tuning knob with two data points. "Same topic in one fold" depends on topics nobody has listed.
  Countries recur across folds. Train against validation scores were never compared.
- **C7, deep learning.** Frozen MiniLM embeddings are transfer learning in the course's sense and
  were the one alternative that showed a gain. The pooled set is the fairer place to test them.
  Fine-tuning or training a network on about 1,240 papers is not justified.

**Verdict on pooling:** probably right for the deployed model, but unproven. The question "does
adding the other year help on committees the model has not seen" has to be answered by a paired
comparison on the same held-out committees, and by training on one year and testing on the other.

### Proposed fixes (awaiting your go-ahead)

1. Write the claim, metric, comparison rule and exclusions before any modelling.
2. One prepared table for both years, with a name-alias table for 2025, an exclusion log with a
   reason per paper, and the same automatic text pipeline for both years.
3. Set aside about one fifth of the committee-years as a final test before any EDA, drawn with a
   fixed seed.
4. EDA on the development part only: sizes, missing text, label and feature distributions by
   committee and year, correlations, feature against target within committee, PCA by year.
5. Baselines and models with scikit-learn pipelines: length only, surface-feature ridge, and
   frozen MiniLM as the one alternative.
6. Three evaluations on the development part: pooled grouped folds, each year alone, and one year
   to the other. Paired intervals for model minus length and pooled minus single year.
7. Open the final test once, then write the second critique.

Three choices are yours: whether to set aside a final test now, what to do with the 49 zeros that
have a paper, and whether to rebuild 2026 from the raw files here or wait for the prepared dataset.

### Your decisions

You approved the fix list with the three recommended choices: set aside a final test now, exclude
the 49 zero scores that have a paper, and rebuild 2026 from the raw files on this machine.

### Rules fixed before any modelling

Written before any paper text was extracted and before any model was fitted. The file is not yet
committed, so the only proof of the order is this log.

**Claim.** A model trained on past conferences ranks the position papers of a committee it has
never seen better than paper length alone does.

**Unit and metric.**

- The unit is a committee-year: one committee at one conference (up to 40).
- Main metric: Spearman rank correlation between the model's order and the human score, computed
  inside each committee-year and averaged with every committee-year counting once.
- Second metric: pairwise order agreement, the share of paper pairs in a committee that the model
  orders the same way as the humans (ties in the human score left out).
- Training scores are reported beside validation scores.

**Labels.**

- 2026: the mean of the graders' totals (sum of the five criteria, before any penalty), after
  dropping grade rows that are all zero. The grader-offset correction is not used: it changed ranks
  by less than 0.001 and it does not exist for 2025.
- 2025: the published position-paper score.
- Main target: the z-score of the label within its committee-year, as chosen on 25 November.
- Sensitivity arm: the label centred within its committee-year but left in points. This tests the
  critique that z-scores amplify noise in committees with little spread. The z-score stays unless
  the centred target is better with an interval entirely above zero.

**Exclusions, each logged with a reason.**

- 2026: the test committee; papers with no file; papers with no grade row left; papers the audit
  rejected.
- 2025: scores of zero; delegations whose grade and paper cannot be matched after a hand-written
  alias table that fixes only spelling and abbreviations. Ambiguous names (Congo against Democratic
  Republic of the Congo) are not matched.
- Both years: papers with fewer than 100 words of extracted text; committee-years left with fewer
  than five papers.

**Text and features.**

- One automatic pipeline for both years: Word text first, PDF text if the Word text is under 50
  words, then the existing automatic section splitter. No hand corrections.
- The 15 existing surface features, centred within the committee-year. Centring uses the papers of
  the committee being ranked, which is how the tool is used: it always sees a whole committee.
- Scaling and the ridge penalty are fitted on training committees only.

**Models.**

- B0, no learning: rank by word count, longer is better.
- M1: ridge on the 15 surface features.
- M2: ridge on frozen MiniLM section embeddings plus the surface features.
- M3: the average of M1 and M2 after each is put on a rank scale within the committee. The weight
  is fixed at one half.
- The year weight is fixed at equal. No other arm will be added after results are seen.

**Splits.**

- Committees are grouped into families by name, so the same committee in both years, and the I and
  II sessions of one committee, always sit on the same side of a split.
- Final test: about one fifth of the families, drawn with seed 20261126 before any text is read.
  If the draw leaves either year with fewer than two test committee-years, the seed goes up by one
  until it does not.
- Development: five folds of whole families, repeated ten times. The ridge penalty is chosen by
  folds inside the training families.

**Three evaluations on the development part.**

1. Pooled: train on both years, test on held-out families.
2. Same year only: the same folds, but the training papers come only from the test committee's
   year.
3. Cross-year: train on all of one year, test on the other, in both directions.

Differences are reported as paired 95% intervals from a bootstrap over families, 2,000 resamples.

**Decision rules.**

- R1, is learning justified: M1 is kept only if M1 minus B0 has an interval entirely above zero.
- R2, pool or not: both years are used unless pooled minus same-year-only has an interval entirely
  below zero for either year. The burden is on showing harm, because the model is meant for a
  future year and a second year is the only evidence of that.
- R3, complexity: M2 or M3 replaces M1 only if its interval against M1 is entirely above zero.
- R4, target: stated under Labels.

**Final test.** Opened once, after the model, target and rules above are frozen. It reports the
chosen model, M1 and B0, trained on the whole development part. Whatever it shows is reported.

**Known limits, stated in advance.**

- The final test is untouched by this study, not pristine. The 2026 committees were used in the
  earlier experiments that produced the 15 features, and all of 2025 was scored once on 7 November
  by the earlier model.
- The course teaches significance tests for classifiers only. A paired bootstrap interval is used
  here for the same purpose: not claiming a difference the data cannot support.

### Data after the rules

All outputs for this run are in `docs/runs/2026-11-26-pooled-strategy/`; its README has the table
of results and the commands. Intermediate files are in `artifacts/pooled/`.

- 1,231 papers kept: 528 from 2025 and 703 from 2026, in 40 committee-years and 29 families.
- Excluded, each with a reason in `artifacts/pooled/exclusions.csv`: 2025, 49 zero scores, 16 grades
  with no paper, 16 papers with no grade; 2026, 25 test-committee papers, 7 audit rejections, 2 with
  no usable grade row, 1 with no file, 1 with too little text.
- The final-test draw (seed 20261126, first try) took 6 families: 9 committee-years, 271 papers.
  That left 960 development papers (358 from 2025, 602 from 2026) in 31 committee-years and 23 families.
- 18 papers needed the PDF text. Every paper got sections from the automatic splitter.

### EDA (development part only)

- Paper length is the same in both years (median 479 and 488 words). Length tracks the score less
  in 2025 (Spearman 0.32 within committee) than in 2026 (0.51).
- On raw features a classifier tells the years apart well (AUC 0.86). After centring within the
  committee it cannot (0.34). The shift between years is mostly a per-committee offset, which the
  centring removes.
- Several features add to length inside a committee, most clearly proposal mentions, lexical
  diversity and reference length.
- 27% of 2025 papers share their score with another paper in the committee, against 19% in 2026.

### Development results

Spearman, 5 folds of whole families repeated 10 times. The ridge penalty was 100 in all 50 fits.

- B0 0.440 [0.377, 0.499]; M1 0.585 [0.530, 0.637]; M2 0.565 [0.509, 0.622]; M3 0.617 [0.565, 0.668].
- M1 training score 0.598 against 0.585 on validation. No sign of overfitting.
- **R1:** M1 - B0 = +0.145 [0.106, 0.192]. Learning is justified.
- **R2:** pooled - same year only = +0.005 [-0.012, 0.018]; 2025 +0.001 [-0.045, 0.028]; 2026
  +0.008 [-0.004, 0.018]. No harm shown, so both years are used. Pooling also does not clearly help.
- **Cross-year:** M1 trained only on the other year still beats length by +0.134 [0.098, 0.176].
  What the model learns carries from one conference to the next.
- **R3:** M2 - M1 = -0.020 [-0.061, 0.025], so M2 failed. M3 - M1 = +0.032 [0.007, 0.059], so M3 was
  chosen. In development the gain came mostly from 2025 (+0.048 [0.008, 0.094]), not 2026 (+0.023 [-0.018, 0.062]).
- **R4:** centred target - z target = -0.001 [-0.005, 0.003]. The z-score stays.

### Final test

Opened once with M3, trained on all 960 development papers. 271 papers, 9 committee-years, 6
families. Numbers from `final_test_results.json`.

- B0 0.491 [0.383, 0.582]; M1 0.607 [0.487, 0.704]; M3 0.638 [0.537, 0.727].
- M3 - B0 = +0.147 [0.086, 0.209].
- M3 - M1 = +0.031 [0.003, 0.066] overall; 2025 -0.006 [-0.019, 0.014]; 2026 +0.078 [0.025, 0.130].
- By year, M3 scores 0.583 [0.414, 0.697] in 2025 and 0.708 [0.637, 0.779] in 2026.
- A second run is refused by the script.

### Second critique

**What improved since the first critique**

- The join is checked and every excluded paper has a logged reason.
- A final test exists, and it was drawn before any text was read.
- Both years go through one automatic pipeline with no hand corrections. That is the condition the
  tool is used in.
- Standard scikit-learn pipelines replaced the hand-written ridge and folds for this study, and nine
  tests cover the new code.
- The model-minus-length interval, missing until now, is reported.
- The pooling question has an answer backed by a paired comparison.
- One criticism was wrong: z-scoring the label instead of centring it made no difference. It was
  tested, not assumed, and the z-score stays.

**What the final test adds**

- **The final test agrees with development.** M3 scores 0.638 against 0.617 in development. Its gain
  over length is +0.147, against +0.145 for M1 in development. The development estimate was not
  optimistic.
- **M3's gain over M1 holds, but only just and only in one year.** Overall it is +0.031 with a lower
  bound of 0.003, just above zero. All of it comes from the 2026 committees (+0.078). In 2025 the
  embeddings add nothing (-0.006). In development it was the other way round (larger in 2025).
  Which year benefits is therefore not stable. The honest reading is a small gain whose size is
  uncertain.
- **"2025 is much harder" is weaker than development suggested.** The 2025 test committees score
  0.583, well above the 0.524 that M3 got on 2025 in development. Committees differ a lot from one
  another. Per committee-year, M3 runs from 0.393 (2025 GA Sixth Committee) to 0.785 (2025
  Historical Supreme Soviet Council). The committee matters more than the year.
- **The test is small.** Nine committee-years in six families give wide intervals: M3 [0.537, 0.727].
  Quote the interval with every number.
- **The test is now used.** Any later change to the model (features, weights, a new arm) has no
  untouched test until the next conference. Development folds can still compare variants, but
  they cannot confirm one.
- **The limits stated in advance still apply.** The 2026 test committees were seen in the earlier
  experiments that produced the 15 features, so the test is untouched by this study, not pristine.

**Still weak, or newly visible**

- **Pooling does no harm but gives no measurable gain** (+0.005 [-0.012, 0.018]). What 2025 adds is
  evidence, not accuracy: a model trained on one year ranks the other year almost as well as a
  same-year model (0.574 against 0.580).
- **It is still mostly a length meter.** The model adds about 0.15 to length alone, and every
  feature is still a count. Nothing here changes the padding result.
- **Deploying M3 has a cost.** It needs a 90 MB model and PyTorch, its gain over M1 is small and
  uncertain, and the 10-second CPU limit has to be measured again. Keeping M1 in the tool and
  reporting M3 as the study result is a defensible choice; it is yours to make.
- **Fewer independent units than it looks.** 23 families in development, 11 committee-years for
  2025 there, and 9 committee-years in 6 families in the final test.
- **"Every paper got sections" does not mean the sections are right.** Almost no paper has
  headings, so sections come from paragraph order and wording. No 2025 split was checked by a
  person, and 2025 needed the wording fallback more often (63 of 528 against 28 of 703).
- **The 2025 label is still undefined.** Whether the published score includes penalties is not
  known, and the meaning of a zero is not confirmed with the secretariat.
- **The years differ before centring.** A classifier tells them apart from raw features (0.86).
  Centring within the committee removes that, which is why the tool must always be given a whole
  committee and never a single paper.
- **Not examined:** the 93 countries that appear in both years, subgroup fairness, and grader
  disagreement as a training weight.
- **The deployed tool is unchanged.** `final_model.py` and `grade.py` still use the old 2026-only
  model, the README still quotes numbers from the old 692-paper dataset, and there is no Dockerfile.
- **Nothing is committed.** The order "rules first, results after" is shown only by this log.
- **The padding detector (C5) is still an open design.** PCA was used only to look at the data.

**Next, in order:** commit this state; decide between M1 and M3 for the tool and retrain it on both
years; measure CPU time again; rerun the padding test on the new model; ask the secretariat about
zeros and penalties in 2025; build the Docker image.

### Who did what

- You set the goal (re-evaluate the training strategy in course order, critique, fix, critique again)
  and approved the fix list and the three choices.
- The reviewing agent wrote the rules above and the first versions of `pooled_data.py`,
  `pooled_eda.py`, `pooled_eval.py` and `test_pooled.py`.
- At your request, to save tokens, an Opus 5.5 agent at medium effort ran the pipeline: the join,
  the extraction, the embeddings, the EDA and the development evaluation. It fixed four bugs in
  `pooled_eda.py` (a rounding-noise correlation, a deprecated plot argument and two layout
  problems) and drafted the results in this entry and the run README.
- The environment is `.venv` with Python 3.12, NumPy 2.5.5, SciPy 1.18.1, scikit-learn 1.9.1,
  PyTorch 2.15.0 (CPU) and sentence-transformers 5.7.0.
- The reviewer checked the work between phases: the split, duplicate texts, and the length-only
  score recomputed with separate code. A CSV header bug came up in review: an arm name
  containing a comma was split into two columns. The agent fixed it, and `development_results.json`
  stayed byte-identical (same SHA-256).
- The permission system blocked the agent from opening the final test. You then approved it, and
  the reviewer ran it once.

### Tool retrained on both years

You decided to keep the plain surface-feature ridge (M1) in the grading tool, not the MiniLM blend,
and asked for the tool to use a model trained on both years.

**What was trained**

- `pooled_model.py train` refits the frozen M1 procedure on all 1,231 papers, development and final
  test together, because evaluation is finished. Nothing was added or tuned: the 15 surface features
  centred within the committee-year, the z-scored label, median imputation, scaling, and the ridge
  penalty chosen by family-grouped folds.
- The penalty is 100, as in all 50 development fits. The largest standardised coefficients are
  lexical diversity, proposal mentions, resolutions words, reference words and word count.
- The model is saved in `models/pooled_surface.json`, a tracked folder. It holds numbers, feature names
  and notes only. `grade.py` and `grade_app.py` use it by default; `--model` still takes another file,
  and `final_model.py train` still works.
- The total is trained on both years. The criterion ranks are trained on the 703 papers from 2026
  only, from per-paper criterion means with the same row filters as the study, because 2025 has no
  criterion marks. The file's notes say which target saw which years.
- The JSON model gives the same deviations as the scikit-learn pipeline on all 1,231 papers, to 5e-15.

**Units**

- `grade.py` reads the deviations as points: it compares them with the dais consensus in points and
  widens the likely rank range by an error in points. The z-unit coefficients are therefore
  multiplied by 11.25, the pooled within-committee spread of the 2026 totals. The factor is stored in
  the file.
- The typical error, 7.7 points, is stored in the model too. It is the within-committee RMSE of the
  total in family-held-out folds, averaged over the 2026 committees. The old error file is not on
  this machine.
- The default grade distribution is now the mean and spread of the 2026 per-paper totals, with no
  grader-offset correction.
- Two small changes keep the tool as it was trained: `grade.py` passes the section-split method and
  body text to the model, and a failed split leaves the section features missing, as in the study.
  No paper in the 1,231 has a failed split, so this changes nothing on the current data.

**CPU time**

- 812 papers in the 24 folders of 2026 papers: median 0.15 s, 95th percentile 0.29 s, slowest 3.3 s,
  peak memory 0.45 GB. The limit is 10 s. The old result was 0.50 s at the 95th percentile.
- The emblem check was not timed, because the emblem bank is not on this machine. The old figure
  included it, and the two runs used different machines.
- Seven papers stop the tool: six Word or PDF files are damaged, and one Word file has a decimal
  line-spacing value that the format check cannot read. The tool should report these papers and
  carry on, not stop the whole committee.

**Padding**

Same manipulations and same measure. The like-for-like numbers come from family-held-out fits, over
1,231 papers in 40 committee-years. The deployed model gives the same numbers within 0.4 points.

| Change | Old 2026-only model | This model |
| --- | ---: | ---: |
| 100 words of filler | 28 | 26 [24, 27] |
| 300 words of filler | 45 | 41 [40, 42] |
| About 100 words of keyword stuffing | 47 | 47 [46, 48] |
| Resolutions pasted twice | 31 | 25 [24, 27] |
| Ten fake references | 13 | 12 [11, 12] |

- No change lowered any paper's rank. Keyword stuffing still takes 91% of the papers outside the top 3
  into it.
- Training on two years did not fix padding, as the 25 November plan expected. The model is still
  mostly a length and keyword meter.

**Tests and records**

- The whole suite ran here for the first time with SciPy: 147 tests, all passed, none failed or
  errored. Three new tests cover the saved model: it reproduces the pipeline's ranking, it ranks a new
  committee, and it holds no text.
- `timing.json`, `padding.json` and a "Deployed model" section are in
  `docs/runs/2026-11-26-pooled-strategy/`.

**2025 zeros**

- You confirmed that a score of zero in 2025 means the paper was disqualified. Excluding the 49
  zero-score papers therefore stands and needs no change.

**Still open**

- The Docker image.
- The project README still quotes numbers from the old 692-paper dataset.
- The secretariat question: do the published 2025 scores include penalties?
- `grade.py` cannot run end to end here: the format penalties (`artifacts/format/run.json`) and the
  emblem bank are not on this machine.
- The tool stops on a damaged file or an unreadable line spacing.
- The tool does not remove emails, IDs and header lines from the text before computing features,
  while the training pipeline did. How much this shifts the features was not measured.
- `padding.json` was assembled by a one-off script, so no single command in the repository rebuilds it.
- The study itself is committed on the local branch `pooled-two-year-study`. The retrained tool is
  not committed yet, and nothing is pushed.

### Unreadable papers no longer stop a committee

You asked for the seven papers that stopped the tool to be reported, not to halt the committee.

**What was wrong**

- `read_paper` in `grade.py` meant to copy the training rule, Word first and the PDF as a fallback.
  But it only fell back when the Word text was short. A file that failed to open raised an error, and
  that error stopped the whole committee. Training caught the same errors and used the other file.
- Of the six "damaged" files, only two are damaged: one Word file is a broken zip and one "PDF" is a
  saved web page. The other four Word files are valid packages whose main part is
  `word/document2.xml`, not `word/document.xml`, as some programs other than Word export them. The
  tool and the training pipeline both look only for `word/document.xml`, so both read these papers
  from the PDF.
- The line-spacing value is `278.00000000000006` with `lineRule="auto"`, set in the document's styles.
  In the Word format an automatic line value counts 240ths of a line, so this is Word's default 278,
  1.16 lines, written as a floating-point decimal. The format check called `int()` on it and failed.

**What the tool does now**

- Spacing and margin values are read as numbers, decimals included. A unit such as "12pt" converts to
  twentieths of a point. A value with no defined meaning leaves only that check unknown. The paper
  above now fails single spacing, as a whole-number 278 always did.
- A paper with one unreadable file is graded from the other. A "Check by hand" line names the file,
  the reason and the error type, and says to ask the delegate to resubmit it.
- A paper with no readable file, or an unexpected failure in reading, splitting or the format check,
  is listed after the ranking with no rank and no grade. The reason is in plain words with the error
  type, in the printed report, a new `not_graded` CSV column and on the page.
- Ranking, centring, the likely ranks, the dais comparison and the "at least two papers" rule use
  only the scored papers. Readable papers get the same ranks and grades as before.
- An unreadable PDF is no longer passed to the format check, which could open a web page as a page.

**Real data**

- The timing run over the 819 papers of 2026, with the same settings as before: 819 graded, 6 of
  them from one file with a flag, 0 not graded. The 95th percentile is 0.32 s per paper, slowest
  3.5 s. `timing.json` was rewritten; the run README still quotes the earlier 812 papers and 0.29 s.

**Tests**

- Five new tests: a damaged Word file with a good PDF, a committee with one paper whose two files are
  both damaged, an unexpected format-check failure, the decimal line spacing, and the page's answer
  for an ungraded paper. The whole suite: 152 tests, all passed.

**Still open**

- Reading the main Word part from the package's relationships would let four papers use their Word
  file. Training reads them from the PDF too, so changing it means rebuilding the study's text.

### Error analysis of the deployed model

You asked for an error analysis of M1 with failure cases and a statement of when the tool should not
be used, because the course requires both and the earlier analysis used a dataset that is not on
this machine. This is description only: no new model, feature, arm, tuning or rule.

**What was done**

- New `pooled_errors.py` reuses `pooled_eval.py`. Development papers get out-of-fold M1 predictions
  from the study's folds (same seed, 10 repeats, averaged per paper). Final-test papers get M1 fitted
  on all development papers, reported apart. `pooled_eval.py final` was not run, and
  `final_test_results.json` kept the same SHA-256.
- A paper's error is its predicted percentile rank in its committee minus its human percentile rank.
- Sanity check: the script reproduces the study's M1 Spearman, 0.585 on development and 0.607 on
  the final test.
- Outputs: `error_analysis.json`, `error_analysis.md`, figures 08 to 11, and an "Error analysis"
  section in the run README. All aggregate: no text, IDs or countries.
- `test_pooled_errors.py` adds 14 unit tests on synthetic data (percentile ranks, rank error,
  thirds, rank bounds with ties, coverage).

**Findings**

- Typical miss: 20.0 percentile points [18.5, 21.4] on development, 20.1 [17.0, 24.4] on the test.
  A random order misses by about 33.
- Inside each length third M1 still ranks (Spearman 0.52, 0.44, 0.38; length alone 0.33, 0.20,
  0.08). But long papers are ranked 11.1 points too high [8.9, 13.3] and short ones 8.3 too low.
  15 of the 20 worst over-rankings are long papers with low human scores; 16 of the 20 worst
  under-rankings are short papers, 18 with high human scores.
- Committees differ: Spearman 0.12 to 0.85. Higher with more score spread (rho 0.46 [0.14, 0.67]),
  lower with more ties (-0.43 [-0.65, -0.15]). Year and ties are tangled. Only 40 points.
- Big misses are not where graders disagree (rho 0.01 [-0.06, 0.08]; 28% of big misses in the
  widest-gap third, 33% expected).
- The likely rank range holds the human place for 85% of papers [82, 88] but spans 60% of the
  committee. Final test: 85%, 60%.
- Awards: the top 3 holds the human best paper in 52% of development committees against 35% for
  length (+0.16 [0.03, 0.32]). On the final test, 44% for both.
- Permanent Security Council members are ranked 7.1 points too low on average [3.2, 10.8]. The 10
  PDF-text papers miss by 35 [18, 48]; too few to judge.

**Decisions and trade-offs**

- The "year" link and the "ties" link cannot be separated with 40 committee-years, so the write-up
  reports both and claims neither.
- The residual figure uses z-scores, not percentile errors, because percentile errors are bounded
  and would show a false funnel at the ends.
- Coverage counts a tied human score as inside when any of its tied places is inside the range.
- The 7.7-point typical error was estimated on these same 2026 committees, so development coverage is
  not fully independent. The final test agrees.

**Still open**

- Nothing is committed.

### Check against the project announcement

You pointed to the course project announcement in your OneDrive course folder. A copy is now in
`course-materials/project/`. Until today the project was checked against a second-hand list in
`docs/instructor_review.md`. That list missed five things the announcement asks for: separation
between data processing, model logic, evaluation and serving; the five problem-definition points;
a final recommendation supported by evidence; a presentation of about five minutes with questions;
and that every team member can explain and defend the work.

Status against the announcement (Path A) at the end of today:

- **Met:** a non-ML baseline; an ML approach; train, validation and test separation with leakage
  controls; metrics tied to the use; a baseline comparison with a range; a reason for the final
  model's complexity; error analysis and failure cases; the real-world constraint measured (0.32 s
  per paper at the 95th percentile against 10 s); responsible ML with evidence on misuse (padding),
  distribution shift (the cross-year test), fairness (permanent members ranked 7 points low) and
  interpretability; a systematic comparison of the pretrained embedding model; experiment records;
  a functional interface; a final trained model file.
- **Partial:** reproducible setup (the data is private, so nobody outside can rerun it, and there
  is no sample data or permission statement); the README (it still quotes the old numbers and the
  wrong privacy claim); the final recommendation (the decision case predates today's results).
- **Missing:** the Dockerized API; the record of each member's contribution; the presentation.
- **To confirm with you:** that "under 10 seconds per paper on a CPU" is the constraint approved at
  the project review.

The announcement grades ownership: each member must be able to explain the split, the
family-held-out folds and what the ranges mean. Most of today's code was written by agents.

### API, Dockerfile and README

You asked for the Dockerized API the announcement requires, an up-to-date README and a contribution
record.

**The option chosen**

- A small FastAPI service in `api.py`. It only serves: it saves the upload, calls `grade.assess` and
  returns its answer. All reading, checking and scoring stays in `grade.py`, `format_rules.py` and
  `final_model.py`.
- Not a container around `grade_app.py`: that is a hand-written local page protected by a session
  token, not a documented API. Not Flask: it has no automatic request checks or docs page.

**What the API returns**

- `GET /health`: the model kind, the SHA-256 of the model file, 1,231 papers, 40 committee-years,
  29 families, the version, and whether format points are available.
- `POST /rank`: one committee's `.docx` and/or `.pdf` files in the form field `files`, paired by
  name as `collect` pairs them. Per ranked paper: rank, number ranked, deviation in rubric points,
  likely rank range, criterion ranks, words read, format points (or null), failed and unchecked
  format checks, things to check by hand, and flags. Then the papers not graded, with the reason
  from `assess`.
- Refusals: fewer than two gradable papers gives 422 with `assess`'s message; another file type or
  a legacy `.doc` gives 415; a repeated or empty file gives 400; a file over 20 MB, more than 400
  files or an upload over 300 MB gives 413.
- Privacy: each request has its own temporary folder, deleted when the request ends, even on an
  error. The log holds one line per request with counts and seconds. Unexpected errors are logged by
  type only, because a traceback can name a file. The Docker command turns the access log off. No
  outbound calls. The docs page says this.

**Running without the format penalties**

- `artifacts/format/run.json` and the emblem bank are not on this machine and will not be in the
  image. Before, `load_inputs` stopped with a missing-file error.
- The change: `load_inputs` returns `None` for the format run when the file is missing. `assess` then
  sets `format_points` to `None` and still lists failed and unchecked checks. `report` prints
  "Format points unavailable" and the failed checks without point values. `grade_app.py` and its page
  show a dash instead of a number. The emblem check was already skipped without its bank; the API
  never asks for it.
- When the file is present, every line runs as before. The ranking never used the penalties; a test
  confirms the API's ranks and deviations are the same with and without them.

**The container**

- `Dockerfile`: `python:3.12-slim`, a non-root user, only the ten modules inference imports and
  `models/pooled_surface.json`, a HEALTHCHECK on `/health`, and uvicorn with no access log.
- `requirements-api.txt`: 24 packages (25 on Windows, with colorama) pinned to the versions in `.venv`, the full list including
  dependencies, installed with `--no-deps`. That keeps out PyMuPDF's extras (onnxruntime, networkx)
  and anything heavy: no PyTorch, sentence-transformers or pandas.
- `.dockerignore` keeps `data/`, `artifacts/`, `.venv/`, `.git`, notebooks, course materials, docs
  and tests out of the build context.

**What was verified, and what was not**

- **The image was not built.** Docker is not installed here.
- What was done instead: exactly the files the image copies were put in a folder outside the
  repository, with a fresh Python 3.12 environment holding only `requirements-api.txt`. The service
  started there, `/health` answered, `/rank` ranked a synthetic committee and reported a damaged
  file, and the wrong-type and one-paper requests were refused.
- That run found a real gap: the first list missed `cloudpickle`, which joblib (under scikit-learn)
  needs, and every `/rank` failed with a missing module. It was added, and the environment was
  rebuilt from scratch to confirm.
- Not checked: the Linux wheels, the non-root user, the HEALTHCHECK and the build itself.

**Speed through the API**

- Two real 2026 committees (read only, Word and PDF for every paper): 32 papers in 7.7 s and 57
  papers in 13.9 s from sending to answer, about 0.24 s per paper with the upload. The ranks and
  deviations were identical to calling `grade.assess` on the same files. No emblem check.
- This project's labelled copy of the papers (made by an earlier download script, not by the
  conference app) names the files `name (12).pdf` and `name (12) word.docx`. `collect` pairs by
  exact name, so these count as two papers unless the Word file is renamed. The timing renamed them
  in the upload. Both the tool and the API behave this way; the README says so.

**Tests and records**

- `test_api.py`: 9 tests with FastAPI's test client and synthetic Word files: health, a committee
  ranked without format penalties, format points with penalties and the same ranks, a damaged file,
  Word and PDF paired by name, too few papers, wrong types and bad uploads, oversize files, and no
  upload left on disk. The whole suite: 175 tests, all passed.
- `README.md` now leads with the two-year study (numbers from the run's JSON files), keeps the
  earlier 2026-only results under a heading that says they are not comparable, corrects the privacy
  statement, and adds "When not to use it", "Data provenance and visibility" and the API.
- `CONTRIBUTIONS.md` has the structure only. Every name, area and commit count is marked TO FILL.

**Still open**

- Build and run the image; check its size and the HEALTHCHECK.
- Permission from the conference to use the papers: to be confirmed by the team.
- Fill in `CONTRIBUTIONS.md`.
- The API has no login. It is meant for `127.0.0.1` or behind the team's own access control.
- Nothing is committed. `models/pooled_surface.json` is not ignored but not committed either; a
  build from a fresh clone needs it committed first.

### Decision case and synthetic sample

You asked for the decision case to rest on today's evidence, and for a synthetic sample so that
someone outside the team can run the system. The announcement asks for both: a final recommendation
supported by evidence, and a repository another person can understand, run and reproduce.

**Decision case (`docs/decision_case.md`)**

- A "Recommendation" section now opens it, in the form of lecture C4.1: **approve with changes**. The
  tool may be used as a second opinion that orders a committee for the chairs' attention and flags
  outliers. It may not replace a grade, set a grade, choose or shortlist awards, or be used where
  delegates know about it.
- The reason: it beats length on unseen committees (+0.145 [0.106, 0.192] in development; final test
  0.607 against 0.491). The evidence against it is stated beside it: padding (+26 for filler, +47 for
  keywords), a rank range covering 60% of a committee, awards no better than length on the final test,
  long papers ranked 11 points too high.
- The condition that would change it: if the frozen model, scored once on the next conference, does
  not beat length with an interval above zero, the decision becomes reject.
- The old question, "can the model replace the third grade?", is no longer claimed as answered. The
  two-year study compares the model with length, not with a single human, because 2025 has no
  per-grader marks. The only model-versus-human numbers are from the earlier study.
- Every new number comes from the JSON files in `docs/runs/2026-11-26-pooled-strategy/`. Numbers kept
  from the earlier study are marked "earlier study, not comparable": the 549 papers and 1,961 grades,
  the 146-hour example, the model-versus-human and panel results, the old top-k table, the criterion
  agreement, the strict-grader and grader-gap thresholds, the 10.8-point flag, the 0.50 s timing, the
  ".doc was 2 of 692" count and the H1 topic evidence.
- The model-versus-consensus flag is now about 15.5 points, twice the 7.75-point typical error stored
  in the model.
- The pilot plan now says the final test is used and the next conference is the next untouched test.
  It lists what must be frozen before it: the model file and its SHA-256 (`7c626d40...d281`, the same
  from `GET /health` and from the file), the text pipeline, the label, the metric, the comparison with
  length and the decision rule.
- Minutes per paper, papers per committee that get a third grade, awards per committee and review
  capacity stay "TO MEASURE". No value was invented for them.

**Synthetic sample**

- `scripts/make_sample.py` (seed 490) writes 60 Word papers into `sample/`: three invented committees,
  each in two invented years, ten papers per committee-year, about 3 KB per file. Countries, topics,
  organisations, treaties, sources and scores are all invented, from templates and word lists in the
  script. No real paper was opened to write them. Every paper's first line, the file properties and
  `sample/README.md` say the data is synthetic.
- A hidden "effort" value drives length, references, proposals and vocabulary, each with its own noise.
  The score is made from those features plus noise, so a model has something to fit.
- Two years instead of one: the study code compares pooled, same-year and cross-year training and
  fails without both years.
- The same seed gives byte-identical files: zip entries carry a fixed date.
- `scripts/prepare_sample.py` stands in for `pooled_data.py join`. It sends each sample paper through
  `pooled_data.extract_one`, so the records have the same fields as the real `papers.jsonl`. Every
  committee-year is development: three families leave no room for a final test.

**One change to `pooled_eval.py`**

- A `--folds` option, default 5. `cross_validate` takes `folds=5` and passes it to
  `StratifiedGroupKFold`; the report's `folds` field records it. Before, 5 was written in the code.
  With the default, the real study runs exactly as before. The sample needs 3, because it has three
  families.

**What was run here**

- `python grade.py sample/2026/nine-seas-assembly`: ten papers ranked, "Format points unavailable",
  without `artifacts/format/run.json` or the emblem bank.
- The API on a local port: `/health` gave the model's SHA-256, and the documented curl commands (bash
  and PowerShell) ranked the same ten papers with nothing left ungraded.
- `prepare_sample.py`, then `pooled_eval.py development --input artifacts/sample --embeddings none
  --output artifacts/sample/run --repeats 2 --folds 3`: 60 papers, 6 committee-years, 3 families, in
  about eight seconds. Its numbers are meaningless and are not quoted anywhere.
- `pooled_eval.py final` was not run.

**Checks**

- `test_sample.py`, 4 tests: the generator is deterministic, the committed `sample/` matches it, a
  sample committee is graded and ranked by the API in the same order, and the prepared records load in
  `pooled_eval.load`. The whole suite: 179 tests, all passed.
- `final_test_results.json` and `development_results.json` are unchanged: `git hash-object` gives the
  same blob as `HEAD`, and their files were last written before today's work. A plain `sha256sum` of the
  working file differs from `git show HEAD:<path> | sha256sum` only because Git writes these files with
  Windows line endings on checkout (`core.autocrlf` is true); with carriage returns removed, the hashes
  match.
- Nothing under `data/` or `artifacts/pooled/`, the model file or the study's result files was changed.

**Still open**

- Nothing is committed.
- The sample shows that the code runs. It cannot show how well the model ranks real papers.
- Flag precision and stability (decision case, section 3.2) are still not measured.

### Padding guard: rules fixed before any run

You asked for a padding detector and left the design to the reviewer. The padding test shows why:
about 100 words of filler lift a paper 26 percentile points in its committee, keyword stuffing 47,
the resolutions pasted twice 25, ten fake references 12. These rules were written before any signal
was computed on a paper. Nothing in them will be changed after numbers are seen; a deviation, if
any, goes in the results with its reason.

**What it is.**

- A review flag only. It never changes a rank, a deviation or a grade. It tells the chair "check
  this paper for padding" and names the signals that fired.
- It is the project's unsupervised part (lecture C5). It learns only from unmodified papers and
  never sees a manipulated one.
- The manipulations below are the team's own synthetic attacks. Nothing is tuned on them. Real
  padding, including text written by a language model, may look different. A flag is a reason to
  look, not proof.

**Text units, fixed.**

- Body: the four rubric sections joined, as in `baselines.extract_features`. Words: its `WORD_RE`,
  compared in lower case.
- Sentences: the body is cut into paragraphs at line breaks, and each paragraph after a `.`, `!` or
  `?` followed by a space. Only sentences of at least 6 words count.
- Reference lines: the non-empty lines of the references section. Digits are removed, then only
  lines with at least 4 words count.

**The signals, one number per paper, higher is more suspicious.**

1. Lexical repetition: the share of body sentences that have a near-copy elsewhere in the same paper.
   A near-copy is a word-set Jaccard similarity of at least 0.8, about one word in ten different.
2. Repetition by meaning: the same share, but a near-copy is a cosine similarity of at least 0.85
   between sentence embeddings of the frozen MiniLM model (`embeddings.py`, pinned revision, cached
   files only, offline). Paraphrases usually score above 0.85 with this model, and different
   sentences on the same topic usually below it. This signal needs PyTorch, so it is optional: without
   it the module still runs and reports the signal as unavailable.
3. Length: body words as a robust z-score within the committee.
4. Resolutions share: resolutions words over body words, as a robust z-score within the committee.
5. Keyword density: treaty, UN-body and proposal matches (the three regexes in `baselines.py`, all
   over the body) per 100 body words, as a robust z-score within the committee.
6. Generic sentences: the share of body sentences whose mean word IDF is below a cut-off. IDF is
   `ln((1 + N) / (1 + df)) + 1` over the training papers' bodies, N papers, df the number of papers
   that use the word. Only words in at least 20 papers are kept; any other word gets the IDF of
   df = 19. The cut-off is the 10th percentile of sentence mean IDF over the training papers'
   sentences, so about one normal sentence in ten counts as generic.
7. Reference repetition: the share of reference lines that have a near-duplicate line (word-set
   Jaccard of at least 0.8 after digits are removed). Zero with fewer than two lines.

- Robust z: `(x - median) / max(1.4826 x MAD, floor)` over the committee's papers, the paper itself
  included. The floors stop a committee with almost no spread from making tiny gaps look huge: 25
  words, 0.02 for the resolutions share, 0.25 matches per 100 words. Negative values are set to zero,
  because padding cannot make a paper shorter or less dense than its committee.
- The two cut-offs (0.8 and 0.85) and the floors are fixed by the reasoning above, not by the
  manipulations.

**Two ways to turn signals into a flag.**

- A, rules (the baseline): a paper is flagged when any signal is strictly above its threshold. Each
  threshold is the same upper quantile of that signal on the training papers. The quantile is the
  smallest one whose union flags no more than the review budget of the training papers.
- B, density-based detector (DBSCAN's noise rule, lecture C5): signals standardised with the
  training papers' mean and spread. A paper's score is its distance to its k-th nearest training
  paper, k = MinPts = 2 x the number of signals (12 without the meaning signal, 14 with it). For a
  training paper itself, it is left out of its own neighbours. Epsilon is the budget quantile of the
  training papers' scores (the k-distance plot). A paper above epsilon is noise and is flagged.
- Review budget: 10% of unmodified papers. 5% and 20% are reported too.

**Evaluation.**

- Data: all 1,231 papers in `artifacts/pooled/papers.jsonl`. No human score is used, so the final
  test papers are included. `pooled_eval.py final` is not run and no study result file changes.
- Folds: five folds of whole committee families, the first repeat of the study's folds
  (`StratifiedGroupKFold`, seed 20261126, by year), as in the padding test. IDF, the generic cut-off,
  thresholds, standardisation and the detector are fitted on the training families' unmodified papers.
- Test papers: each held-out paper unmodified, and under each manipulation of
  `scripts/padding_test.py`: filler 100, filler 300, keywords 100, resolutions twice, ten fake
  references, plus one new one, "reworded twice": the resolutions followed by a copy with a fixed,
  hand-written list of word substitutions and the sentence order reversed. It tests the meaning
  signal against a paraphrase. Committee statistics are recomputed with the changed paper in place.
- Reported with 95% family-bootstrap intervals (`pooled_eval.family_interval`, per committee-year
  rates): the false-flag rate on unmodified held-out papers; the detection rate per manipulation;
  the share of manipulated papers on which each signal fires; and the undetected gain per
  manipulation, the held-out gain in `padding.json` times the share missed. The new manipulation's
  gain is measured with the padding test's own code.

**Decision rules.**

- R5, rules or detector, decided first on the six signals that need no PyTorch: the rules are kept
  unless the detector's mean detection rate over the six manipulations, at the 10% budget, beats the
  rules' with a paired interval entirely above zero.
- R6, lexical or meaning-based repetition, decided second within the variant R5 chose: the meaning
  signal goes into the tool only if adding it raises the mean detection rate at the 10% budget with
  a paired interval entirely above zero. It costs PyTorch and a 90 MB model. Otherwise the tool uses
  the lexical signal and the write-up says what the meaning signal would have added.

**In the tool.**

- The chosen variant is refitted on all 1,231 papers and saved as `models/padding_guard.json`:
  numbers, the common-word IDF table, thresholds and notes. No paper text and no IDs. If the detector
  wins, its stored training points are signal vectors only.
- `grade.py` adds one plain-language flag line for a flagged paper, naming what fired. The API
  returns it in the existing flags field. Without the guard file, or with fewer than five papers in
  the committee, the check is skipped and the report says so.

### Padding guard: results

Run after the rules above, with no change to them. Every number is in
`docs/runs/2026-11-26-pooled-strategy/padding_guard.json`; the write-up is `padding_guard.md` in the
same folder.

**What was run**

- `scripts/padding_test.py` got the new manipulation, "reworded twice": the resolutions followed by a
  copy with 38 fixed word swaps and the sentence order reversed. Its gain was measured with the
  padding test's own code (`--pooled`, output in `artifacts/padding_guard/padding_test`): +23.9
  percentile points held-out. The five older manipulations came out exactly as in `padding.json`.
- `scripts/padding_guard_eval.py evaluate`: five family folds over all 1,231 papers. The MiniLM files
  were found offline, so both signal sets were evaluated: 28,513 unique sentences embedded.
- No paper was left unchanged by any manipulation. No human score was used. `pooled_eval.py final`
  was not run, and `padding.json`, `timing.json` and the study's result files have the same Git blob
  as `HEAD`.

**Results at the 10% budget, six signals without PyTorch**

| | Rules (A) | Detector (B) |
| --- | ---: | ---: |
| Unmodified papers flagged | 9.1% [7.0, 11.6] | 8.8% [6.7, 10.9] |
| 100 words of filler | 98.5% [97.8, 99.1] | 98.8% [98.2, 99.3] |
| 300 words of filler | 100% | 100% |
| Keyword stuffing | 100% | 100% |
| Resolutions pasted twice | 99.9% [99.8, 100] | 99.9% [99.8, 100] |
| Resolutions reworded twice | 98.7% [98.2, 99.3] | 98.7% [98.2, 99.3] |
| Ten fake references | 57.1% [52.6, 61.0] | 59.3% [56.0, 62.6] |
| Mean over the six | 92.4% [91.6, 93.0] | 92.8% [92.2, 93.4] |

- Training papers flagged, averaged over folds: rules 9.7%, detector 10.1%. The budget holds.
- Which signal fires: repeated sentences on 97% to 100% of filler, stuffing and both repeated
  resolutions; keyword density on all stuffed papers; reference repetition on 55% of fake-reference
  papers and nothing else catches them; generic sentences on 6% or fewer of any padding.
- 5% budget: rules flag 5.4% [3.5, 7.5] of unmodified papers and 19.5% of fake references. 20%: 17.9%
  [15.2, 20.7] and 90.1%. The repeated-text paddings are caught at every budget.

**Decisions**

- **R5: rules.** Detector minus rules on mean detection: +0.004 [-0.0005, 0.009]. The interval
  touches zero. At 5% the detector would have won (+0.011 [0.006, 0.017]) and at 20% it lost
  (-0.004 [-0.007, -0.0001]); 10% was the budget fixed in advance.
- **R6: lexical.** Within the rules, adding repetition by meaning changed mean detection by -0.014
  [-0.021, -0.008]. It caught a few more reworded papers (+0.007 [0.003, 0.010]), but a seventh signal
  under the same budget raises every threshold, and fake-reference detection fell from 57% to 48%.
  The tool needs no PyTorch.

**Undetected gain (held-out gain times the share missed, rules at 10%)**

- Ten fake references: 4.95 [4.50, 5.47] of 11.55 points.
- 100 words of filler 0.40 [0.23, 0.57]; reworded twice 0.30 [0.17, 0.44]; pasted twice 0.02;
  300 words of filler and keyword stuffing 0.
- The interval carries only the detection uncertainty, not the gain's.

**What the numbers do not show**

- The test filler cycles five sentences, so 100 words repeat one, and repetition is what catches
  97% of it. Without that, the other signals fire on 26% to 44% of those papers (bounds from the
  per-signal shares; no new run). Varied filler would mostly pass. The generic-sentence signal does
  not catch it.
- "Reworded twice" swaps only common words, so most sentences remain near-copies by word overlap.
  It did not stress the meaning signal. A full paraphrase was not tested.
- The attacks are the team's own; real padding, including text written by a language model, may look
  different. A flag is a reason to look, not proof.

**The tool**

- `models/padding_guard.json`: the rules on the six signals, refitted on all 1,231 papers. Shared
  quantile 0.977, 9.7% of papers flagged. Thresholds: any near-copy sentence; length z above 2.02;
  resolutions-share z above 2.33; keyword z above 2.50; generic share above a third; reference
  repetition above a half. 2,854 common words with their IDF. No text, no IDs.
- `grade.py` runs the guard after scoring and adds one "Possible padding (check by hand; the rank is
  not changed): ..." flag naming what fired. The report and the API's new `padding_check` field say
  whether it ran; it is skipped without the file or with fewer than five graded papers. `/health`
  reports `padding_guard`. The Dockerfile copies `padding_guard.py` and the guard file.
- CPU, same settings as `timing.json` (819 papers, 12 threads): the guard adds 0.002 s per paper;
  the whole path is 0.15 s median, 0.29 s at the 95th percentile, 3.3 s at most
  (`timing_with_guard.json`). Limit 10 s.

**Tests and records**

- `test_padding_guard.py`, 15 tests: each signal on invented text, the budget for both variants, a
  pasted-twice and a keyword-stuffed paper flagged in a synthetic committee, the skip messages, the
  missing meaning signal, ranks and deviations identical with and without the guard, and the saved
  file holding no text. The whole suite by `python -m unittest discover`: 206 tests, all passed (191
  without the new file; the 179 counted earlier was presumably a narrower run).
- Figures 12 (detection), 13 (k-distance plot) and 16 (which rule fires). Figures 14 and 15 had been
  written meanwhile by the awards work in the same folder, so the third padding figure took 16.

**Deviations from the rules**

- None in the definitions, cut-offs, budget or decision rules. One addition: figure 16 shows the
  seven-signal rules so the meaning column is visible; the tool's six-signal numbers are in the JSON.

**Still open**

- Nothing is committed.
- Whether flagged papers are papers the humans graded lower was not checked.
- Fake references hidden among ten or more real ones, varied filler, and full paraphrases are not
  caught.
- On the synthetic sample (`sample/`), 8 of 10 papers in one committee are flagged for repeated
  sentences, because `make_sample.py` builds papers from shared templates. This says nothing about
  real papers, but someone trying the sample will see the flag on most papers.

### Padding guard: post-hoc stress test

Added after the pre-registered results above were seen, at the reviewer's request. The reason: the
pre-registered filler and keyword attacks repeat a sentence (the filler cycles five sentences, the
keyword text is one sentence pasted three times), and repetition is what the guard caught. A careful
delegate would not repeat a sentence. This test is not part of R5 or R6, and nothing was changed in
response: same folds, thresholds, signals, budget and `models/padding_guard.json`.

**What was run**

- Two new manipulations in `scripts/padding_test.py`, kept apart from the pre-registered list and
  run only with `--post-hoc`: `filler_100_distinct` (about 100 words from eight new bland sentences,
  none repeated) and `keywords_100_distinct` (about 100 words from five different sentences naming
  treaties, UN bodies and proposals). No two sentences in either are near-copies (largest word-set
  Jaccard 0.19 and 0.23; a new test checks it).
- `scripts/padding_guard_eval.py evaluate --post-hoc`: the six deployed signals, rules (A) at 10% and
  the detector (B) for reference. Output: `padding_guard_posthoc.json`. Its false-flag rates match the
  main run exactly, as they should.
- The default commands were rerun afterwards. `padding_guard.json`, `padding.json`, the padding test's
  `summary.csv` and `models/padding_guard.json` have the same SHA-256 before and after.

**Results (held-out families, 10% budget)**

| | Gain under M1 | Rules (A) | Detector (B) | Undetected gain (A) |
| --- | ---: | ---: | ---: | ---: |
| 100 words of filler, distinct sentences | +27.9 [26.5, 29.1] | 31.9% [27.4, 36.2] | 31.2% [26.6, 36.0] | 19.0 [17.8, 20.2] |
| 100 words of keywords, distinct sentences | +45.9 [45.1, 46.7] | 100% | 100% | 0 |

- Gains are from the padding test's own code (held-out M1, committee bootstrap as in `padding.json`).
- Non-repeating filler is caught by length (23%) and resolutions share (11%). Generic sentences fire
  on 0.2%. At 5% the rules catch 15.8%, at 20% 51.6%.
- Non-repeating keywords are caught by keyword density alone (99.8%).

**What it means**

- The 98.5% for filler held only because the test filler repeats itself. Non-repeating filler is now
  the largest undetected gain, about 19 percentile points, ahead of fake references (about 5).
- Keyword stuffing is caught whether or not it repeats.
- `padding_guard.md`, the run README, the project README and `docs/decision_case.md` now say so next
  to the headline rates.

**Checks**

- Whole suite: 207 tests, all passed.

### Award shortlist: rules fixed before any run

Written on 26 November 2026, before `pooled_awards.py` was run on the real papers. No model, feature
or tool changes in this step; it only measures.

You asked for award selection to be "fixed". The error analysis found that M1's top 3 held the
chairs' best paper in 52% of development committees against 35% for length, but in 44% against 44%
on the final test. Before changing anything, three questions need numbers: how good one human is at
the same task, how the hit rate grows with the size of the shortlist, and whether M3 beats M1 at the
top of the list.

**Target and metric.**

- The best paper of a committee-year is the paper with the highest human score. If several tie for
  best, a shortlist holding any of them is a hit.
- hit@k is the share of committee-years whose best paper is in a method's top k. Reported for
  k = 1, 3, 5, 8, 10, and for shortlists sized as a share of the committee: 10%, 20%, 30%, 40%, 50%,
  rounded up to a whole paper. Committees differ a lot in size, so the share version is the main one.
- When a method ties papers at the edge of its shortlist (word count can tie, and one grader's
  totals often do), the hit counts as the chance of a hit if those ties were broken at random. A tie
  is never read as a decision. If k is at least the committee size, the hit is 1.

**Arms (development papers only).**

- Out-of-fold, the study's five family folds and seed, 10 repeats averaged per paper.
- B0 length only; M1, the deployed ridge on 15 surface features; M3, the rank average of M1 and the
  MiniLM model, as in the study. No other arm, feature or tuning.

**Human ceiling (2026 development committees).**

- Grade rows filtered as in `pooled_data.join_2026`: all-zero rows and rows outside the rubric range
  dropped. Only papers kept in the study and with at least three usable grade rows.
- For each grader in a committee: order that grader's papers by the grader's own total. The best
  paper is defined from the mean of the other graders' totals on the same papers. The same hit
  rates are computed for that grader's shortlist, sized on the grader's own number of papers.
- A grader counts only with at least 5 such papers. Average over graders, then over committees.
- Like for like: M1 and M3 are scored against the same "other graders' best" target, on the same
  papers, averaged the same way.
- The same is reported for the 2026 final-test committees, as part of the final-test check.

**Intervals.** 95% bootstrap over committee families (`pooled_eval.family_interval`, 2,000 resamples,
seed 20261126), paired for differences.

**Decision rules.**

- R7: M3 is offered for an award shortlist only if hit@top-20% for M3 minus M1 on development has
  an interval entirely above zero. Otherwise M1 stays.
- R8: the recommended shortlist size is the smallest share of the committee at which the chosen
  arm's development hit rate has a lower interval bound of at least 0.80. If no share up to 50%
  reaches it, the conclusion is that the tool cannot produce a useful award shortlist, and that is
  what gets reported.

**Final test.** The same numbers for its 9 committee-years, from models fitted on all development
papers, reported apart as a check. It was already opened; it chooses nothing. `pooled_eval.py final`
is not run and its results file does not change.

**Known limits, stated in advance.**

- 31 development committee-years is few.
- The best paper is often decided by a small margin or a tie.
- Nothing here can be confirmed on an untouched test until the next conference.

### Award shortlist: results

`python pooled_awards.py` (about 90 seconds). Outputs in `docs/runs/2026-11-26-pooled-strategy/`:
`awards.json`, `awards.md`, figures 14 and 15. Tests: `test_pooled_awards.py` (12). A rerun gave an
identical `awards.json`. `final_test_results.json`, `papers.jsonl` and `table.csv` have the same
checksums as before the run.

You asked whether award selection can be fixed. The answer is: not as a top 3, and not by changing
the model. What the tool can honestly offer is a long shortlist for the chairs to read.

**Development (31 committee-years), hit rate by shortlist share.**

- Top 10%: length 0.37 [0.22, 0.52]; M1 0.61 [0.44, 0.78]; M3 0.68 [0.50, 0.85].
- Top 20%: length 0.45 [0.31, 0.59]; M1 0.84 [0.72, 0.94]; M3 0.73 [0.58, 0.88].
- Top 30%: length 0.61; M1 0.87 [0.76, 0.97]; M3 0.90 [0.79, 1.00].
- Top 40%: length 0.74; M1 0.94 [0.84, 1.00]; M3 0.94 [0.84, 1.00].
- Top 50%: length 0.87; M1 0.94; M3 0.94. Two committee-years miss even at half the committee.
- Fixed sizes for M1: top 1 0.32, top 3 0.52 (matches the error analysis), top 5 0.71, top 8 0.90.
- M1 beats length at every share up to 40% (top 20%: +0.39 [0.24, 0.55]).

**One human grader.** 16 committee-years of 2026 with three graders per paper, 48 graders. Each
grader's own order is scored against the other two graders' best.

- One grader: top 3 0.51 [0.32, 0.71]; top 10% 0.45; top 20% 0.70 [0.51, 0.88]; top 40% 0.92.
- Same target, same papers: M1 top 20% 0.73 [0.54, 0.90]; M3 0.67 [0.48, 0.86].
- M1 minus one grader at top 20%: +0.03 [-0.18, 0.22]. No grader-model difference is clear of
  zero at any size. The model is about as good as one grader at this task, and neither is good at
  a top 3.

**Decisions.**

- R7: M3 minus M1 at top 20% = -0.11 [-0.23, -0.01]. Not above zero, so M1 stays. At 10% and 30%
  the sign flips; this is noise from 31 committees.
- R8: M1's lower bounds for 10% to 50% are 0.44, 0.72, 0.76, 0.84, 0.84. The recommended
  shortlist is the top 40% of the committee.

**Final test (9 committee-years, a check only).**

- Top 40%: M1 0.78 [0.33, 1.00]; length 0.78; M3 0.89 [0.57, 1.00]. The list missed in 2 of 9.
- Top 20%: M1 0.67; length 0.78; M3 0.61. Top 3: M1 0.44; length 0.44; M3 0.28.
- Three test committees have three or more graders: one grader 0.92 at top 20%, M1 0.75.
- It does not support anything stronger than "a long list to read".

**Why a top 3 cannot work.**

- No development committee had a tie for best, but the median gap from best to runner-up is 0.21
  of the committee's spread (1.7 points), and under a quarter in 58% of committees.
- On the final test the median gap is 0.10, with one tie in 9.

**Limits.** 31 development committee-years is few; one committee moves a rate by about 3 points.
The human ceiling covers 2026 only and its target uses two graders. The final test was already
opened, so the 40% rule can only be confirmed at the next conference.

**Next, yours to decide.** Whether the tool should drop its "top 3" framing and mark the top 40% of
a committee as "read first for awards". No change has been made to the tool.

### Award reading list in the tool

You decided the tool should drop the "top 3" framing and mark a reading list for awards. This step
changes what the tool shows. It does not change the model, any rank, deviation, grade or flag.

**Why "top 3" was the wrong promise**

- A top 3 asks the tool to name the winner, or nearly. Nobody can do that from one reading: one
  chair's top 3, checked against the other chairs, held their best paper 51% of the time; M1's top 3
  held the human best paper in 52% of development committee-years.
- The best paper usually wins by a small margin (median gap 0.21 of the committee's spread), so
  close papers swap places between any two readers.
- The earlier line "no better than length" came from the top 3 on the final test (44% against 44%).
  It was true for that measure but answered the wrong question.

**What the tool shows now**

- `grade.py`: each ranked paper has `award_reading_list`, true for the top 40% of the ranked papers
  by rank, rounded up to a whole paper (`AWARD_READING_SHARE = 0.40`, rule R8 in `awards.md`). The
  rounding is the same as in `pooled_awards.py`. Ranks use the minimum method, so a tie at the edge
  keeps both papers on the list.
- The text report has one line: how many papers are on the list, that it is a reading list and not
  a choice of winner, and the development figure, 94% [84, 100]. Listed papers carry
  "[award reading list]" on their line. The CSV has the column.
- A paper that could not be graded is never on the list. When there is one, the report says it has
  to be read by the chairs anyway.
- `api.py`: `award_reading_list` on each ranked paper, `award_reading_list_size` and
  `award_reading_share` in the response, and a paragraph in the docs text.
- The ranking page marks listed rows with a small grey "award list" tag next to the paper name, and
  the footnote explains it in one sentence.
- README, `docs/decision_case.md`, the error analysis and the run README now say: the tool cannot
  name a winner, and neither can one chair alone; it can cut the award reading to the top 40%. The
  error analysis keeps its original numbers with a pointer to `awards.md`. The decision case adds the
  reading list's hit rate as a reported measure for the next conference.

**What was not changed**

- The model (`models/pooled_surface.json`), the ranking logic, the study's result files and
  `awards.json`. M3 was not brought in: it did not pass R7.

**Checks**

- New tests: list size for committees of 0 to 45 papers (rounding up, including 35, where 0.4 x 35 is
  not exactly 14 in floating point), ranks, grades, deviations and flags identical with and without
  the list, a not-graded paper never on it, the report line and CSV column, and the API fields.
- Whole suite: 210 tests, all passed.

**Still open**

- The 94% rests on 31 development committee-years; the lower bound is 84%. On the final test the
  list held the best paper in 7 of 9, the same as length. That neither confirms nor contradicts it.
- It can only be confirmed on untouched data at the next conference.
- 40% is a long list: about 13 papers in a committee of 31. It saves reading time, not the reading.
- Padding can push a paper onto the list, as it can push the rank. The padding flag still applies.
- The number of awards per committee is still to confirm with the secretariat.

### Placed grade hidden by default; ranking page checked

The text report, the CSV and the ranking page printed a "grade" for every paper. That number was only
the paper's rank placed on the usual grade scale, and it is more spread out than the model's
information justifies. A chair would read it as the model's mark, which the decision case does not
allow. You hid it by default and kept it behind an explicit option.

**What the tool shows now**

- By default: rank, likely rank range, criterion ranks, format, flags and the award reading list. No
  grade. The opening line says "The model ranks papers; it predicts no grade."
- `--scale-position` on `grade.py` and `grade_app.py` (off by default) adds the placed rank, always
  labelled "scale position 92.4 (the rank placed on the usual grade scale; not a predicted grade)".
  The opening line names the scale's mean and spread. The CSV column is
  `scale_position_not_a_predicted_grade`; the page adds a "Scale position" column and the scale
  settings.
- Without the option, the page server does not send the number at all.

**What depended on the placed number**

- Nothing else. The grader flags and the model-versus-dais flag use the deviations, not the placed
  number. `assess` still computes it, so ranks, deviations, likely ranges, padding flags and the
  reading list are unchanged. The API never showed it.

**What the page check found** (one synthetic 2026 committee plus a truncated copy of one paper)

- The remove button, the likely range dash and two other characters were garbled: the file held
  UTF-8 text that had been read as Windows-1252 and saved again. Fixed to the real characters.
- The footnote explained format points while the column showed only dashes. It now says the fitted
  penalties are missing and failed rules are listed in each paper's details.
- The "award list" tag could read as an award shortlist. It now says "award reading list".
- The not-graded row, the padding flag text and the detail view read well in light and dark mode
  and at phone width; the table scrolls inside its frame.

**Checks**

- New tests: no grade in the default report, CSV or page response; the labelled scale position in
  each when asked for.
- Whole suite: 212 tests, all passed.

## 27 November 2026

### Fine-tuned text encoder: rules fixed before any run

Your instructor said that text is still not solved with traditional machine learning, and you asked
whether to add a small language model. A small language model was already tried in October as a
grader and as a checklist reader, and it did badly (0.225 against 0.547 for the ridge on one
committee, and about 24 seconds per paper on a CPU). The frozen MiniLM embeddings were tested on 26
November and did not beat the count-based ridge on their own. What has not been tried is fine-tuning:
continuing to train a pretrained text encoder on these papers and marks. You approved running that
as one experiment. These rules were written before any code for it existed.

**Why run it.** The error analysis shows the deployed model leans on length, and the padding test
shows it can be gamed. A model that reads the text might do better on both. It might also do no
better: about 1,200 papers is little data for fine-tuning.

**The model, M4.**

- Encoder: `microsoft/deberta-v3-small`, pretrained weights at a pinned revision, downloaded once.
- Input: the paper's body text (the four sections joined, no reference list), cut at 1,024 tokens.
- Output: one score per paper. Papers are ranked by it inside their committee, as with M1.
- Training objective: for two papers from the same committee-year, the one with the higher human
  score should get the higher model score (a pairwise logistic loss). No cross-committee pair is
  ever formed, so committee leniency cannot leak in.
- Settings, fixed: learning rate 2e-5, weight decay 0.01, warm-up over the first tenth of the
  steps, batches of 8 papers from one committee-year, at most 6 epochs, one random seed
  (20261127). None of these is tuned.
- Early stopping: one fifth of the training families are held out inside each training run. The
  epoch with the best rank agreement on them is kept. The test families play no part in this.
- M5: the average of M1 and M4 after each is put on a rank scale within the committee, weight one
  half, as M3 was built.

**Evaluation.**

- Development papers only (960 papers, 31 committee-years, 23 families), the five family folds of
  the study's first repeat. M1 is recomputed on exactly these folds so the comparison is paired.
- One repeat, not ten: fine-tuning is slow. The intervals will be wider than the study's and are
  quoted with every number.
- Main metric: mean Spearman within committee-year, with 95% family-bootstrap intervals, and the
  paired differences M4 minus M1 and M5 minus M1. Training against validation scores are reported.
- Length: Spearman inside each third of the committee by length, and how far the longest third is
  over-ranked, for M4 beside M1.
- Padding: the same held-out papers, changed by the six planned manipulations and the two post-hoc
  non-repeating ones, with the gain in percentile points measured exactly as in `padding.json`.
- CPU time per paper for M4 on the processor, against the 10-second limit.

**Decision rule R9.**

- M4 or M5 becomes the recommended model only if both hold: its Spearman minus M1's has an interval
  entirely above zero, and its mean padding gain over the manipulations is not higher than M1's.
- If it is more accurate but easier to game, that is reported and M1 stays in the tool.
- If it is not more accurate, that is reported as evidence that the simple model is enough here.
- The tool is not changed by this experiment in any case. Changing it is your decision afterwards.

**The final test.**

- M4 and M5 are not scored on the nine final-test committee-years during this experiment.
- If R9 passes, M4 or M5 is scored on them exactly once, beside M1, as a confirmation. Those papers
  were opened for M1 and M3 on 26 November, so this would be a check, not a pristine test.

**Limits stated in advance.**

- One seed and one repeat: a single fine-tuning run varies from seed to seed.
- 1,024 tokens covers a paper of about 700 words; longer papers are cut at the end.
- It adds code and a model that each team member has to be able to explain.

## 28 November 2026

### Fine-tuned text encoder: results

Run overnight on the GPU (five folds of about five minutes each), then the padding scores, then the
CPU timing alone on the machine, then `pooled_finetune.py evaluate`. Outputs:
`docs/runs/2026-11-27-finetuned-encoder/` (README, `results.json`, four figures). 23 tests pass.

**Accuracy (mean Spearman within committee-year, 95% family interval).**

- M1 0.582 [0.526, 0.633], M4 0.648 [0.586, 0.703], M5 0.647 [0.591, 0.697].
- M4 - M1 = +0.067 [0.021, 0.109]; M5 - M1 = +0.066 [0.038, 0.091]; M5 - M4 = -0.001 [-0.021, 0.022].
- The gain shows in both years: 2025 0.469 to 0.566, 2026 0.644 to 0.693.

**Padding (mean percentile points gained over the eight manipulations).** M1 31.2 [30.3, 32.1],
M4 5.4 [4.2, 6.6], M5 19.2 [18.3, 20.2]. M4 marks filler down (-11 to -15 points), but keyword
stuffing in distinct sentences still lifts it 35 points, and repeating or rewording the resolutions
about 17. The change reached M4's token window in 99.6% of changed papers, so this is not truncation.

**Length.** The longest third is over-ranked by 11.2 rank points under M1 and 6.1 under M4. Spearman
inside the longest third: 0.37 for M1, 0.53 for M4. Among the shortest papers M4 is no better.

**Training against validation.** M4 reaches about 0.81 on its training papers and about 0.63 on the
inner-validation families; M1 has almost no gap. Kept epochs: 4, 3, 6, 3, 2. Early stopping did real
work here.

**CPU.** Median 0.37 s, 95th percentile 0.52 s, slowest 0.95 s per paper (60 papers, 6 threads,
model load excluded). Well inside 10 s.

**R9.** Both M4 and M5 pass: more accurate with intervals above zero, and lower mean padding gain than
M1. The tool is unchanged, as the rules said.

**What the rules did not settle.**

- R9 does not say which model to recommend when both pass. M4 and M5 are equally accurate; M4 is
  much harder to pad; M5 keeps the ridge's explainable features in the score and has the narrower
  interval. Choosing now, after seeing these numbers, is a post-hoc choice and should be written down
  as one.
- The final-test confirmation (score the chosen model once on the nine final-test committee-years
  beside M1) waits for that choice. It has not been run.

**Realisations.**

- The padding result is the bigger one. Accuracy rose by about 0.07, but the model that reads the text
  turns the cheapest trick (filler) from a gain of 26 to 42 points into a loss.
- The one hole left, keywords in fresh sentences, is the one a determined student would find. It is
  worth saying plainly in the tool's limits if M4 is adopted.
- One small fix after the first evaluate: two figure legends covered data points, so they were moved
  outside the plot. `results.json` was byte-identical on the rerun, as it should be with fixed seeds.

### Final-test confirmation of the fine-tuned encoder: rules fixed before the run

R9 passed for both M4 and M5 on the development committees. The rules of 27 November allow one
confirmation on the nine final-test committee-years, on one model, and left open which one. You
asked for the best course to be taken. These rules were written and committed before the model for
the confirmation was trained and before any final-test paper was scored by it.

**Which model, and why.** M4, the fine-tuned encoder on its own. M4 and M5 were equally accurate in
development (the difference is -0.001 [-0.021, 0.022]). M4 is much harder to pad (mean gain 5.4
against 19.2) and is one model, not two. This choice was made after seeing the development results.
That is what development data is for; the final-test papers played no part in it.

**The model that is scored.**

- One M4, trained by exactly the procedure used in development: the same encoder and revision, the
  same settings, the same seed (20261127), the pairwise loss within committee-year, at most six
  epochs, and the best epoch chosen on one fifth of the training families held aside.
- It is trained on all 960 development papers, as M1 was for its own final test. No final-test
  paper is read during training or when the epoch is chosen.

**The scoring.**

- The 271 final-test papers are scored once. The result file is written once, and the script
  refuses to run again once it exists.
- Reported: mean Spearman within committee-year for M4, with a 95% family-bootstrap interval; the
  same for M1, taken from `final_test_results.json` of 26 November without recomputing it; the
  paired difference M4 minus M1 with its interval; and the score per committee-year.
- M5 is not scored. Padding is not measured on the final-test papers.

**How it will be read.**

- Nine committee-years in six families give wide intervals, so this can confirm or fail to confirm
  the development result, but it cannot measure the gain precisely.
- Confirmed means the paired difference is above zero. Clearly confirmed means its interval is
  entirely above zero. If the difference is zero or negative, that is reported as a failure to
  confirm, and the development result is described as unconfirmed.
- These committees were opened for M1 and M3 on 26 November, so this is a check, not a pristine
  test. The next conference is the untouched test.
- Whatever it shows, nothing about M4 is changed afterwards.

**The tool.** The confirmation does not change the tool. That is a separate step, decided after the
result is known.

### Final-test confirmation of the fine-tuned encoder: result and decision

You said to do the best thing. The reviewer took that as your approval to run the one confirmation
the rules above allow, on M4. Outputs: `docs/runs/2026-11-27-finetuned-encoder/final_test_confirmation.json`,
and a new section and "Decision" in that folder's README.

**How it was run.**

- An earlier session was interrupted while the final model was training. No model had been saved.
  The reviewer restarted `pooled_finetune.py train-final` from scratch, after the rules above were
  committed.
- The final M4 trained on all 960 development papers (758 to fit, 202 in five held-aside families to
  choose the epoch), seed 20261127, 6 epochs of about 57 seconds, 5.8 minutes in all.
- It chose epoch 6, the last allowed one. Inner validation was flat at the end: 0.744, 0.744 and 0.745
  for epochs 4 to 6.
- Model file SHA-256: `86f6184096a17063e5bed8146f00ccddce76ffe7884c45bc9b961561f0199ab6`. The file in
  `artifacts/finetune/final/` still has this hash.
- `pooled_finetune.py confirm` then scored the 271 final-test papers once. No final-test paper was
  read before that single run.

**Result (mean Spearman within committee-year, 95% family interval, 9 committee-years, 6 families).**

- M4 0.648 [0.507, 0.760]; M1 0.607 [0.487, 0.704], read from the 26 November file.
- M4 - M1 = +0.041 [-0.012, 0.070]. By year: 2025 +0.024 [-0.042, 0.077], 2026 +0.062 [-0.005, 0.123].
- M4 is ahead in 5 of the 9 committee-years.
- In development the gain was +0.067 [0.021, 0.109]; here it is smaller, with the same sign.

**Reading, under the rules written beforehand.** Confirmed (the difference is above zero), but not
clearly confirmed (its interval includes zero).

**Deviations from the rules.** None found. Checked against the confirmation file: M4 only, M5 not
scored; same encoder, settings and seed; epoch chosen on one fifth of the training families (epoch 6
has the highest inner validation, 0.7447 against 0.7439); M1 read from `final_test_results.json`, not
recomputed (the values match); paired difference and per-committee scores reported; padding not
measured on the final test; the result file written once. One thing the rules did not require but is
worth recording: the code for `train-final` and `confirm` was committed 16 seconds after the final
model finished training and about 20 seconds before `confirm` wrote its scores. The rules themselves
were committed before training.

**Decision.** The tool keeps M1, the ridge on 15 surface features. M4 is recorded as the recommended
next model, to be confirmed at the next conference. Reasons:

- The final-test gain is positive but its interval includes zero (+0.041 [-0.012, 0.070]). Nine
  committee-years cannot settle it.
- It is one training run with one seed. Fine-tuning varies between runs, and this was not repeated.
- Its strongest result, resistance to padding (mean gain 5.4 against 31.2 percentile points; filler
  lowers a paper's rank instead of raising it), was measured on development papers only and against
  the team's own synthetic attacks. Keyword stuffing in fresh sentences still lifts a paper by about
  35 points.
- Shipping cost: a 568 MB weight file that cannot go in git, PyTorch in the tool and the Docker image,
  a GPU to retrain, and weights no one can read (the ridge's can be read).
- The course asks that the final level of model complexity be justified. The evidence so far says
  "promising", not "proven".

**What would change it.** M4, frozen now (the file with the SHA-256 above, kept outside git), beats M1
at the next conference with a paired interval above zero, and its padding gain on those papers stays
lower than M1's. A retrained M4 is not the frozen one: GPU training is not bit-for-bit reproducible.
The decision case now lists this as the candidate rule in its freeze table.

**What the team gains regardless.** A measured answer to "is traditional machine learning enough for
text here?": the count-based model is a strong baseline, a fine-tuned text encoder is better on the
evidence so far and much harder to pad with filler, and the simple model stays deployed until that is
confirmed.

**Documentation changed.** The run folder README (confirmation, limits, decision, how to rebuild the
model), the project README (the encoder section, and one line under "When not to use it"),
`docs/decision_case.md` (M4 as the main candidate improvement, with the condition for adopting it;
verdict unchanged, approve with changes) and `CONTRIBUTIONS.md` (an owner row for the experiment and
three things each member should be able to explain). The ordinary test suite passes.

**Still open.**

- The Docker build has not been run.
- The contributions record: owners and members are still TO FILL.
- The final presentation.
- Format penalties.
- Permission from the conference to use the papers and grades, and to run shadow mode.
- Repeated seeds for M4, to see how much one fine-tuning run varies.
- Measuring padding with attacks the team did not write (for example text written by another person
  or by a language model).

### Tool switched to the fine-tuned encoder, with the ridge as fallback

After reading the decision above, you asked: "if we can make a better one why dont we?" You decided
that the grading tool should rank with the better model, M4, with the ridge (M1) as an automatic
fallback. This reverses "the tool keeps M1" from earlier today. You also stated two facts to record:
the delegates' papers are anonymised, and the delegates signed consent to the use of their data.

**What was built.**

- `encoder_rank.py` decides which model ranks. The encoder is used only if the ridge was not asked
  for (`--ridge`, `PAPERGRADER_RIDGE_ONLY=1`), the weights folder exists (default
  `artifacts/finetune/final`, or `--encoder` / `PAPERGRADER_ENCODER`), PyTorch, transformers and
  sentencepiece are installed (looked up without importing them), the pinned tokenizer files match
  their hashes, and `model.safetensors` has the SHA-256 of the file scored on the final test
  (`86f6184096a17063e5bed8146f00ccddce76ffe7884c45bc9b961561f0199ab6`). Otherwise the ridge ranks,
  exactly as before. A mismatching hash is not an error: the tool falls back and says why.
- The model is the tested file, unchanged. Nothing was retrained, fine-tuned or averaged.
- It is loaded once per run or per server, on the first committee, so a ridge-only run never imports
  PyTorch. If loading or scoring fails, that committee is ranked by the ridge and the reason is shown.
- Inference: CPU, one paper at a time, body text of the four sections, 1,024 tokens, through
  `pooled_finetune.py`'s own `load_model`, `tokenize`, `score` and `body_text`.
- `grade.py`, `grade_app.py` and `api.py` all use it. Every output names the model that ranked: the
  report's first line, the CSV's `ranked_by` and `ranked_by_note` columns, the page's summary, and
  `ranked_by` / `fallback_reason` in the API's `/rank` and `/health`.
- Criterion ranks still come from the ridge's criterion targets; M4 predicts the total only. The
  report says so.
- The Docker image stays slim and ridge-only (no PyTorch, no weights); `encoder_rank.py` was added to
  its file list because `grade.py` imports it.
- `scripts/time_grading.py --encoder` times the encoder per paper inside the real grading path.

**Calibration (`pooled_finetune.py calibrate`, written to `models/encoder_m4.json`).**

- What `grade.py` needs from the encoder is a "deviation" in points: the likely rank range compares
  deviations with one typical error, and the model-versus-dais flag compares them with the dais
  consensus in points. Ranks alone would not do.
- One number converts: M4's score is standardised within the committee and multiplied by a slope.
  The slope is least squares through the origin of the human score's within-committee z-score times
  the pooled 2026 within-committee spread (10.82 points, as `pooled_model.py` does for the ridge), on
  M4's within-committee z-score.
- Fitted on the development out-of-fold scores of the five folds (`artifacts/finetune/fold*/scores.csv`
  joined to the development rows only). The final model's own scores on these papers would be
  in-sample, so they were not used. No final-test row was read; `confirm` and `pooled_eval.py final`
  were not run.
- Slope: 7.11 points per within-committee standard deviation (0.657 in z units).
- Typical error, computed as for the ridge's 7.7 (within-committee RMSE of the total in 2026 points,
  per 2026 committee-year, averaged): 7.52 points over the 20 development 2026 committee-years. The
  ridge on the same folds, same measure: 7.67. The slope was fitted on the same scores (one number).

**Award reading list.** The 40% share stays (rule R8 fixed it for the ridge; it was not re-chosen).
On the development out-of-fold scores, with `pooled_awards`' functions and family bootstrap, M4's top
40% held the best paper in 94% [84, 100] of 31 committee-years, exactly the same committee-years as
the ridge on the same folds (difference 0). The lower bound, 0.84, is above 0.80. The report quotes the
hit rate of the model that ranked.

**CPU time with the encoder** (`scripts/time_grading.py --committees`, all 819 papers in the 24
committee folders of 2026, the same settings as the ridge's timing with the guard; written to
`docs/runs/2026-11-27-finetuned-encoder/timing_with_encoder.json`).

- Whole grading path per paper: median 0.47 s, 95th percentile 0.75 s, slowest 3.93 s. The encoder's
  own part: 0.31, 0.47 and 0.98 s. Limit: 10 s.
- Loading the model: 5.9 s, once per run or server. Checking the weight file's hash: 0.6 s.
- Peak memory: 1.52 GB with the model loaded (0.46 GB with the ridge alone).
- The ordinary `.venv` has PyTorch 2.15.0 (CPU build) and transformers 5.24.1, which load the weights,
  but not sentencepiece, which the DeBERTa-v3 tokenizer needs. Nothing was installed. For the timing
  and the real check below only, sentencepiece 0.2.3 was borrowed from `.venv-gpu` by appending its
  site-packages at the end of the module search path, so every other package came from `.venv`.

**Checked for real once.** `grade.py` on `sample/2026/glacier-orchard-committee` (ten invented papers)
with the encoder and with `--ridge`: both ran; the first lines named M4 and M1; the criterion ranks
were identical; the overall orders agreed with Spearman 0.90; three of the four award-list papers were
the same. The sample is invented text, so this proves only that the path works.

**Tests.** 15 new tests (`test_encoder_rank.py`, no GPU, no real weights, a stub scorer): fallback when
the folder is missing, when the hash differs, when forced (option and environment), when a library is
missing and when the encoder fails; ranks follow the encoder while criterion ranks stay the ridge's;
the likely range uses the encoder's error; report, CSV, page and API name the model; the award line
quotes the active model's hit rate; a ridge-only run does not import torch; the recorded hash equals
the confirmation's. The whole suite: 258 tests pass. No existing test was changed.

**What is unchanged.** The ridge file, its criterion ranks, the padding guard, the format checks, the
40% share, the study's result files and the final-test confirmation. With `--ridge`, or without the
weights, the output is the same as before apart from the first line and the two new CSV columns.

**Risks accepted.**

- The final-test gain's interval includes zero (+0.041 [-0.012, 0.070]): better on the evidence so
  far, not proven.
- One training run with one seed.
- A black box: the ridge's 15 weights can be read, the encoder's cannot.
- The weights live outside git, so a machine without them ranks with the ridge. Every output says which.
- Keywords written as fresh sentences still lift a paper about 35 percentile points under M4, so the
  restriction on use where delegates know what the tool rewards stays.

**Documentation changed.** README (the switch, the honest label, padding, how to get the weights,
Quick start, the API, repository map, "When not to use it", and the data provenance line now gives
your statement), `docs/decision_case.md` (the tool's model and evidence; verdict still approve with
changes; a proposed rule for keeping M4 at the next conference, to be confirmed before the freeze),
the run folder README ("Decision reversed (28 November 2026)"), `CONTRIBUTIONS.md` and
`docs/TECHNICAL.md`.

**Still open.**

- The ordinary `.venv` lacks sentencepiece, so on this machine the tool falls back to the ridge until
  it is installed (`pip install sentencepiece`, 0.2.3 tested).
- The existing API tests use the default model choice; on a machine with the weights and all three
  libraries they would rank with the real encoder.
- The proposed rule for keeping M4 at the next conference needs your confirmation.
- The README still describes the papers as containing names and delegate IDs, and redaction as not a
  guarantee of anonymisation; that may need reconciling with your statement that the papers are
  anonymised.
- Repeated seeds for M4; padding attacks written by someone else; the Docker build; the contributions
  record; the final presentation; format penalties.

**Checked by the reviewer after the switch**

- The ordinary environment lacked `sentencepiece`, which the encoder's tokenizer needs, so the tool
  was falling back to the ridge on this machine. It is now in `requirements-nlp.txt` and installed.
- With it installed, `grade.py` on a synthetic sample committee ranks with M4 and says so in its
  first line; with `--ridge` it ranks with M1 and says why. Both were run and read.
- The API tests and the sample test now ask for the ridge explicitly, so they test the same thing on
  a machine with the weights as on one without. The encoder has its own tests with a stub scorer.
- The README's two statements on privacy were reconciled: the team states the papers are anonymised
  and consent was signed; the pipeline's own automatic redaction is an extra step and is not a
  guarantee by itself.
- The whole suite: 258 tests, all pass, with the weights and the tokenizer library present.

## 1 December 2026

### Chairs against the model on matched 2026 panels: rules fixed before the first run

Written before `pooled_chair_comparison.py` existed or was run. It measures only: no model, feature,
threshold or tool change. It reuses saved scores: M4's held-out development scores
(`artifacts/finetune/fold0-4/scores.csv`) and final-test scores (`artifacts/finetune/final/
final_test_scores.csv`), M1 refitted on the same five family folds as M4 (the study's first repeat),
and M1 fitted on all development papers for the final test. Grade rows are filtered as in
`pooled_awards.usable_total`.

**Why.** The decision case compares the model with length, and with one chair only through the
awards ceiling. It has no matched count of what one chair, two chairs and the model each get right on
the same papers, and no retrospective version of the Stage 1 rule "panel with the model replacing one
grader, minus all-human panel".

**Eligible cases (strict matching).** 2026 committee-years only (2025 has no per-grader marks). A
paper is eligible if it is in the study and has exactly three usable grade rows. Papers are grouped by
their exact set of three graders (a panel); a panel counts if it has at least 5 eligible papers. Papers
with two, or four or more, usable rows are left out and counted. Development committee-years are the
analysis; final-test 2026 committee-years are reported apart as a check (already opened; chooses
nothing).

**Part A, one chair against the model, judged by the same remaining chairs.** For each chair of a
panel: the target is the mean of the other two chairs' totals on the panel's papers. Arms: that chair's
own totals; M4 (the tool's ranking model); M1 (the fallback); length; a random order (expected value).

**Part B, retrospective two-chair decision against model-assisted priority.** For each chair of a
panel, held in reserve: the target is the reserved chair's own totals, a label no arm uses. Arms:
two chairs (mean of the other two totals); one chair plus the model (the within-panel percentile rank
of one of the other two chairs and of the model, averaged with weight one half, no tuning; averaged
over which of the two chairs is kept); one chair alone; the model alone; two chairs plus the model
(rank average with the two-chair mean, weight one half). This is a retrospective proxy for a policy,
not the policy: nobody read papers in the model's order, and no chair saw a model score.

**Outcomes, for every arm.** (1) Spearman with the target over the panel's papers (0 when either is
constant). (2) Reading-list hit: the target's best paper (any tied for best) is in the arm's top 40%,
rounded up, with ties at the edge counted as the chance of a hit (`pooled_awards.hit`). (3) Reading
position: the expected position, reading in the arm's order with random tie-breaking, at which the
first target-best paper is reached, as a count and as a share of the panel. Cases whose target is
constant are dropped and counted.

**Averaging and intervals.** Average over the cases of a committee-year, then over committee-years;
95% bootstrap over committee families (`pooled_eval.family_interval`, 2,000 resamples, seed
20261126), paired for differences. Also reported: case-level discordant counts for the reading-list
hit (one arm hits and the other misses), and the number of committee-years where a difference is
above, at or below zero.

**Workload counts (no hours).** Per case and in total: papers on the 40% list; chair readings needed
to grade the eligible papers under two chairs (2 per paper) and under one chair plus the model (1 per
paper). Minutes per reading are not known, so no hours are given; *t* stays TO MEASURE.

**Pre-specified contrasts.**

- A1 (reported, no rule): M4 minus one chair, reading-list hit and Spearman, Part A.
- B1, primary: one chair plus M4 minus two chairs, Spearman with the reserved chair, Part B.
  Margin -0.05, as in the Stage 1 row of the decision case. Reading: "non-inferior in this
  retrospective proxy" if the lower bound is above -0.05; "worse" if the upper bound is below -0.05;
  otherwise "inconclusive". Whatever the reading, it does not meet the Stage 1 rule, which needs the
  frozen model on an untouched conference.
- B2 (reported): two chairs plus M4 minus two chairs. B3 (reported): M4 alone minus two chairs.
- The same contrasts with M1 are reported beside them.

**Known limits, stated in advance.** About 16 development committee-years; M4's held-out scores are
one repeat of the folds and one training run; the target in Part B is one chair, a noisy label;
nothing here measures time, chair behaviour or a real reading order; the final-test check covers few
committee-years. Outputs are aggregate only: no paper, grader, delegate or committee names or IDs.

### Chairs against the model on matched 2026 panels: results

`python pooled_chair_comparison.py` (about 20 seconds). Output: `docs/runs/2026-12-01-chair-comparison/
chair_comparison.json` and the run folder README. Tests: `test_pooled_chair_comparison.py` (11). The
study's inputs (`papers.jsonl`, `table.csv`, the 26-nov result files) have the same checksums as before
the run. No model, feature or tool change.

- Development: 16 committee-years, 16 families, 473 of 602 papers eligible (129 had fewer than three
  usable rows), one panel per committee-year, 48 cases.
- Part A (target: the other two chairs): one chair 0.607 [0.559, 0.655], M4 0.663 [0.618, 0.704], M1
  0.617, length 0.481. M4 − one chair +0.055 [0.007, 0.109] (8 committee-years ahead, 8 behind).
  Top-40% list: one chair and M4 both 0.917 (44 of 48), 3 discordant cases each way.
- Part B (target: the reserved chair). B1, primary: one chair + M4 − two chairs +0.006 [-0.017, 0.031];
  lower bound above -0.05, so "non-inferior in this retrospective proxy". With M1: -0.014 [-0.047,
  0.018]. B2: two chairs + M4 − two chairs +0.041 [0.022, 0.062]. B3: M4 alone − two chairs -0.028
  [-0.067, 0.015]. A second chair adds +0.083; M4 added to one chair adds +0.089.
- Workload counts: 946 chair readings under two chairs, 473 under the proxy; reading list 196 of 473
  papers. No hours: *t* is not measured.
- Final-test check: 2 committee-years with an exact three-chair panel (6 cases); too few to read.

What this does not show: any time saved, any chair's behaviour with a model order, or any approval.
The recommendation is unchanged: second opinion, no grade replaced. Replacing a chair stays the
question for Stage 1 at the next conference.

**Re-run after a tie fix.** The coordinator found that `assisted` divided each percentile rank before
adding, so equal rank sums could round apart (0.4 + 0.8 is not 0.6 + 0.6 in floating point); it now
adds the ranks and divides once (test added). Reading-list hits and reading positions already rounded
ties at 1e-9 and did not move; Spearman moved in the third decimal. The figures above are the re-run's:
B1 +0.006 [-0.017, 0.031] (was +0.005 [-0.016, 0.029]), same reading; B2 now 15 of 16 committee-years
ahead (was 14).

**Correction note for the presentation (1 December 2026).** Checked this section against the corrected
`chair_comparison.json`: no stale result remains above. Authoritative primary contrast: development +0.0061
[-0.0166, 0.0311]; final test, two families only, +0.0328 [0.0276, 0.0379]; with M1 -0.0141 [-0.0473, 0.0190].
The deck, speaker notes, Q&A and sources now quote these figures, the 2026 workload counts (68 chairs, 1,980
grades, 703 papers, from `workload_cadence.json`), the warm and cold timings (`boundary-result.json`), and the
encoder as "higher mean on both splits; ahead in five of nine final committee-years" instead of "ahead
everywhere". Placeholder text for member names was removed; no names or personal shares are claimed. The
slide builder is now kept in `docs/presentation/builder/`, with the rebuild commands in
`docs/presentation/BUILD.md`.

## 2 December 2026

### Checked against the course rubric before submission

Before submission the project was read against the course's 13-criterion rubric, criterion by
criterion, to see where a reviewer could find the evidence for each level and where it was missing.

**What was found.**

- No expected result was written down for a fresh task, so a reviewer could run the sample but not
  check the answer.
- The study's numbers could be rerun only with the private papers; nothing let an outside reader
  re-derive them from the committed records.
- Reliability had been tested on damaged real files and in unit tests, but not as a planned set of
  ordinary, difficult and failure cases through the real server.
- The 10-second limit had been measured only on real papers, far below it; where it is crossed was
  not known.
- No final-test interval for M1 − B0 or M4 − B0 was reported, although the per-committee-year values
  to compute them were committed.
- The ridge hash quoted in the decision case did not match the file in Git.
- The evidence for each criterion was spread over the work log, the run folders and the README.

**What was added.**

- `scripts/verify_results.py` recomputes every headline mean and interval from the committed
  per-committee-year records, with the same function and seed that wrote them, and checks the
  README's quoted numbers. Tolerances follow from the records' rounding: 0.0001 for means and
  interval bounds, 0.00015 for paired differences, the printed precision for README quotes, exact for
  counts, names and hashes. No Monte Carlo allowance is needed, because the same seed draws the same
  resamples. Result: 74 passed, 0 failed, 6 derived, 1 not recomputable (the encoder's development
  intervals: `results.json` holds no per-committee values). `docs/REPRODUCE.md` explains each check
  and traces each headline number to its record.
- **Derived final-test intervals.** The script also prints M1 − B0 and M4 − B0 on the final test:
  M1 − B0 +0.1157 [+0.0206, +0.1987], M4 − B0 +0.1566 [+0.0638, +0.2239]. For 2026 alone, M1 − B0 is
  +0.0658 [-0.0660, +0.2089], which includes zero. These are summaries derived from the recorded
  per-committee-year values, not a new opening of the final test: no model was run and no test paper
  was read.
- **Expected sample result.** `docs/expected/` holds the expected output for
  `sample/2026/nine-seas-assembly` with the ridge forced; `scripts/check_sample.py` runs the
  committee through `grade.py` and the API, compares both with it and prints `MATCH`. The scores are
  invented, so a match shows the code runs, not how well the model ranks.
- **CI workflow, not yet run.** `.github/workflows/ci.yml` runs the light tests, the verification and
  the sample check, and builds the Docker image and runs `scripts/docker_smoke.py`. It has not run,
  and the image has still never been built.
- **Reliability run** (`docs/runs/2026-12-02-reliability/reliability.md`): 44 cases through the real
  server and `grade.py`, on synthetic inputs, with the expected behaviour fixed in the script first.
  The first run passed 41; three defects were found and fixed, each with a test: a PDF with no text
  layer was ranked as a 0-word paper (now not graded, with a request to resubmit); a missing or
  truncated model file gave a traceback (now one plain line); a server killed during a request left
  that request's uploads on disk (now removed when the service next starts, POSIX only). The second
  run passed 44 of 44. It also records that the tool has no duplicate check.
- **Stress test** (`stress_timing.md`, ridge path, synthetic papers): the 10-second limit is crossed
  only for PDF papers of about 100,000 body words (13.04 s at the 95th percentile); Word papers of
  100,000 words take 4.30 s and committees of 400 papers 0.01 s per paper. The time goes to the
  padding guard, which compares every pair of sentences. The encoder was not stress-tested.
- **Hash mismatch.** The quoted ridge hash (`7c626d40...`) is the file with CRLF line endings; the
  file as stored in Git hashes to `a47cd351...`. `.gitattributes` now keeps `models/*.json` and
  `docs/expected/*.csv` as LF, and the decision case quotes the LF hash.
- **Evidence map.** `docs/rubric_evidence.md` lists, for each criterion, what each level asks, the
  evidence and where it is recorded, and what is not shown. The README has a "Start here" block and a
  reviewer's guide that point to it.

This work was done by AI agents (Claude) at the user's request, and checked by re-running each
script.

**Still open.**

- One real case traced through the current workflow.
- Minutes per paper and the other TO MEASURE inputs of the decision case.
- The record that the 10-second constraint was approved at project review.
- `CONTRIBUTIONS.md`: every owner is still TO FILL.
- The Docker build.
- The policy baseline (a third chair only on disagreement).
- A development-set M4 − B0 interval.
- Repeated seeds for M4.

## 3 December 2026

### Docker image built and smoke-tested for the first time
- Installed Docker Engine 29.1.3 (`docker.io` from Ubuntu's archive) inside the existing WSL2 Ubuntu 24.04,
  as its root user: no Windows admin prompt and no Docker Desktop licence. Chosen over Docker Desktop
  because WSL already existed and the project needs only the engine.
- `python3 scripts/docker_smoke.py --build` (run inside WSL on the Windows checkout): built with the
  committed `Dockerfile` and pinned `requirements-api.txt` unchanged, image 757 MB. `/health` reported the
  M1 ridge with the expected fallback reason (no encoder weights in the image). Ranked the synthetic
  committee (10 papers, 0 not graded) in 0.31 s; MATCH with `docs/expected/nine-seas-assembly_ridge.csv`.
- A rebuild with no changes took 1.6 s (every layer cached). Because the pinned requirements are copied
  and installed before the code and model files, changing a model JSON or a module rebuilds only the
  copy layers; only a change to `requirements-api.txt` reinstalls packages.
- Removes "The Docker build" from the open list of 2 December. Not covered: the encoder (M4) is still
  not in the image, and OCR (`rapidocr_onnxruntime`) is not installed, so scanned PDFs are reported, not read.

## 4 December 2026

### Course materials removed from the repository and its history
- The repository is made public. `course-materials/` held the instructor's EECE 490 lecture slides and
  notes and the project announcement (36 files, with two AUB email addresses). They are not ours to
  publish, so the folder was removed from every commit with `git filter-repo --path course-materials
  --invert-paths` and the branches were force-pushed. Every commit ID changed; older entries in this log
  that quote commit IDs refer to the history before the rewrite. A full copy of the old history is kept
  privately outside the repository.
- The entry "Check against the project announcement" above still names `course-materials/project/`;
  that folder no longer exists.
- Known gap: GitHub keeps the commits of pull requests #1 to #8 under their own read-only references,
  so the old files stay reachable from those pull-request pages until GitHub Support purges them.

### Renamed PaperGrader to PaperRanker

- Why: the tool orders a committee's papers for the chairs; it never sets a grade. "Grader" said
  the opposite of the recommendation (a second opinion, the dais grades).
- What changed: the module (`papergrader.py` -> `paperranker.py`), its tests, the five notebooks,
  the course map and presentation files, the API title, the Docker image (`paperranker-api`), the
  environment variables (`PAPERRANKER_*`) and every name in the docs and UIs.
- Kept for compatibility: `papergrader.py` is now a two-line shim, so old imports and
  `python papergrader.py` still work; `encoder_rank.py` copies any `PAPERGRADER_*` variable to its
  `PAPERRANKER_*` twin when the new one is unset; the review UI keeps its `papergrader-*`
  browser-storage keys so saved drafts survive; the Colab notebook accepts the Drive folder and the
  weights archive under either name.
- Not rewritten: this log above this entry and `docs/runs/**` are records of what was run under the
  old name; the notebooks' recorded outputs stay as they ran.
- The Colab notebook still pins commit 7ed28df, the tested code from before the rename. It runs no
  module by name, so the pin needs no change.
- The final presentation PDF and PPTX were rebuilt from `deck.json` (25 slides, as before). The
  course map, `docs/instructor_review.pdf` and the old instructor deck are renamed files only; their
  text still says PaperGrader.
- Same day: one merge commit (b6cec56) had been made with the address john@users.noreply.github.com,
  which GitHub credits to the unrelated account "john". Its author was rewritten to the project
  address and main force-pushed (8faba43 -> 6dbadf0, same files).

### Third chair only on disagreement: rules fixed before the first run

Written before `pooled_third_reading.py` existed or was run. It measures only: no model, feature,
threshold or tool change. It reuses the 1 December panels and saved scores
(`pooled_chair_comparison.panels`, `m4_scores`, `m1_scores`) and grade rows filtered as in
`pooled_awards.usable_total`.

**Why.** The instructor review (flaw 1, change 9) and the rubric evidence (criterion 3) name the
policy baseline that needs no model and was never simulated: two chairs grade every paper and a third
chair grades it only when the first two disagree. The question it answers: how much of the full
three-chair result does that policy recover per third reading, and does the model choose the papers
for a third reading better than the chairs' own disagreement does?

**Eligible cases.** As on 1 December: 2026 committee-years, papers with exactly three usable grade
rows, grouped by their exact set of three graders, panels of at least 5 papers. Each panel gives three
cases, one per choice of the chair who is the third reader (C); the other two are the first readers
(A, B). Development committee-years are the analysis; final-test 2026 committee-years are reported
apart as a check (already opened; chooses nothing).

**Target.** The current practice's result: the mean of all three chairs' totals on each paper.

**Policies (one score per paper).** Two chairs: the mean of A and B. Third reading on a set S of
papers: the mean of A, B and C on S, the mean of A and B elsewhere. The set S is chosen by a trigger:
- disagreement: the largest |A − B|;
- M4: the largest |percentile rank of (A + B) − percentile rank of M4| within the panel;
- M1: the same with M1 (the fallback);
- length: the same with body word count (a trigger that needs no learned model);
- random.
Budget: the share of the panel's papers that get a third reading, 10%, 20%, 30% and 50%, rounded up
to whole papers. Ties in a trigger at the edge of the budget are broken at random; every case is
averaged over 50 draws (seed 20261204), and the random trigger over the same 50 draws. Also reported,
without a budget: a third reading when A and B are 28 or more points apart (the gap the README quotes
for "one paper in ten"), with the share of papers it triggers.

**Outcomes.** (1) Spearman with the target over the panel's papers. (2) Reading-list hit: the
target's best paper (any tied for best) in the policy's top 40%, ties at the edge as the chance of a
hit (`pooled_awards.hit`). (3) Third readings, as a count and a share of eligible papers. Cases whose
target is constant are dropped and counted.

**Averaging and intervals.** Average over the cases of a committee-year, then over committee-years;
95% bootstrap over committee families (`pooled_eval.family_interval`, 2,000 resamples, seed
20261126), paired for differences; the number of committee-years above, at and below zero.

**Pre-specified contrasts, at a 20% budget (chosen now, before any result).**
- T1, the policy baseline: disagreement trigger minus two chairs, Spearman. Reported, no rule.
- T2, primary: M4 trigger minus disagreement trigger, Spearman. Reading: "the model chooses third
  readings better than the chairs' disagreement" if the interval is entirely above zero; "the chairs'
  disagreement chooses better" if entirely below; otherwise "no difference shown".
- T3: disagreement trigger minus random trigger, Spearman. Reported, no rule.
- The same contrasts at the other budgets, with M1 and length, and for the reading-list hit, are
  reported beside them and choose nothing.

**Known limits, stated in advance.** The target contains C's grade, so every policy reaches 1.0 when
every paper gets a third reading; the comparison between triggers at the same budget is fair (each
reads C on the same number of papers), the absolute level is not a measure of truth. About 16
development committee-years; M4's held-out scores are one repeat and one training run; the order in
which chairs graded is unknown, so "first two" is every choice in turn, not the real order; nothing
here measures time or chair behaviour. Outputs are aggregate only: no paper, grader, delegate or
committee names or IDs.

### Third chair only on disagreement: results

`python pooled_third_reading.py` (about 30 seconds). Output: `docs/runs/2026-12-04-third-reading/
third_reading.json` and the run folder README. Tests: `test_pooled_third_reading.py` (12). No model,
feature or tool change.

- Development: 16 committee-years, 16 families, 473 of 602 papers eligible (129 had fewer than three
  usable rows), 48 cases (each chair in turn as the third reader).
- Two chairs alone: Spearman 0.935 [0.922, 0.946] with the three-chair mean.
- T1 (20% budget): disagreement trigger − two chairs +0.004 [-0.005, 0.012]; at 50%, +0.017
  [0.004, 0.028]. A third reading when the two are 28+ points apart triggers 3.4% of papers and adds
  +0.002 [-0.000, 0.004].
- T2, primary (20%): M4 trigger − disagreement trigger +0.001 [-0.009, 0.010]: "no difference shown".
  M1 +0.001 [-0.011, 0.011], length -0.003 [-0.011, 0.005].
- T3 (20%): disagreement − random +0.003 [-0.003, 0.010]; not clear of zero at any budget. M4 − random
  is above zero at 10%, 30% and 50%, each under +0.01.
- Reading-list hit: 1.000 for every policy, two chairs included, so it separates nothing.
- Final-test check: 2 committee-years, 6 cases; too few to read.

Reading: the third grade moves a committee's order very little once two chairs have graded, so the
choice of which papers get it (disagreement, model, length or chance) makes no difference that this
data can show. The recommendation is unchanged. The target contains the first two chairs' grades, as
stated in the rules, so the level is high by construction; only the comparison between triggers is fair.

## 23 December 2026

### A licence for the repository

You asked for a licence and said you did not mind which. The repository was public but had none, so
others could read the code without permission to reuse it.

I chose the GNU Affero General Public License v3.0. The first thought was MIT, because it is shorter
and more permissive. The dependencies ruled it out as the clear choice: `text_pipeline.py`,
`format_rules.py` and `coat_of_arms.py` import PyMuPDF, whose open-source edition is AGPL-3.0. An MIT
label could make people think they can reuse the whole tool in closed software.

The trade-off is that some companies avoid AGPL code. Moving to MIT later would mean replacing
PyMuPDF and getting every contributor's agreement.

The README says what the licence leaves out: the bundled fonts, the private papers and grades, and
other organisations' names and emblems.

You asked for it to go straight to `main`, without a pull request. Still open: both team members wrote
this code, and the other one's agreement is not recorded here yet.

### Links to student work removed from the README

You asked for the public links to sensitive data to go. The README had two: the instructor's folder
(all papers, the grades and the encoder weights) and a demo folder with one real committee's 40 papers
and its chairs' marks. Both are gone, and the demo section now points to the invented sample. The film
link stays, because the film is not student data.

The trade-off is that the instructor can no longer reach the folder from the README and needs the link
from the team. The old links are still in the Git history, so removing them here does not close the
folders. Still open: restricting the sharing of both folders in Google Drive.

## 25 December 2026

### Time saved added to the README

You said the time really was saved: about 1,200 fewer papers read and more than 150 hours. The README
said that chair time saved was not measured and that no hours were claimed, so it disagreed with you.

The results section now gives both figures, separately from what the study counted (946 readings
against 473). A first version named you and the date; you asked for that to go, and it did. I did not call them measured, because nothing in the repository shows how
they were worked out, and the study's own notes say that no reading was timed.

Still open: how the two figures were calculated. Once that is written down, the README can show it. The
decision case, the rubric evidence and the presentation notes still say that hours are not measured;
they describe the study and were left as they are.
