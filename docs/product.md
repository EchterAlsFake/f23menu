# What deserves a key?

Students watching lectures, developers reading a screenshot and multilingual desktop users have a common problem. A useful sentence is on screen or in their headphones, but moving it into their work means switching tools, retyping or rewinding. The goal is to finish that one job while the original window stays in place.

## What might actually save time?

| Job | Evidence | Design consequence |
| --- | --- | --- |
| Understand unfamiliar text | In a [2016 dictionary study, Table 2](https://files.eric.ed.gov/fulltext/EJ1112430.pdf), mean lookup time was 0.82 s for a pop-up and 8.41 s for a typed lookup. This clock measured the lookup gesture, excluding reading. The study involved language learners using dictionaries. | Remove retyping. Offer translation of explicitly supplied text when available. Reserve OCR for pixels. A region gesture has its own cost, so compare against the user’s usual translator. |
| Draft a message | A [dictation pilot, Table 5](https://aclanthology.org/W15-1825.pdf) timed three participants doing corrections. Ratios of typing time to total dictation and editing time ranged from 1.008 to 1.545. Participants read prepared text. | Test long drafts first. Include review and insertion time. Short replies, code and exact terminology may favor typing. |
| Make a usable transcript | In [seven research interviews, paragraph 74](https://www.qualitative-research.net/index.php/fqs/article/download/4129/5072), correcting Whisper output averaged 3.5 hours per hour of audio. The authors cite manual benchmarks of 5–6 hours. These were different samples. | A student may only need two sentences. Let them mark just those sentences and skip correcting the rest. |
| Find the right moment again | In the [15-person NoteVideo study](https://synteraction.org/assets/files/Monserrat%20et%20al.%20-%202013%20-%20NoteVideo%20facilitating%20navigation%20of%20blackboard-s.pdf), mean navigation times were 32.8 s with a visual index, 43.9 s with scrubbing and 49.3 s with a transcript. Only the visual index was significantly faster than both others. The study used blackboard lectures. | Pair a saved quote with an optional visual cue. Whether a manually clipped slide helps as much as that full index remains open. |

[Live captions in a study of 129 students](https://link.springer.com/article/10.1007/s10639-023-11784-8) improved participation for a lower-proficiency group, with no demonstrated grade improvement. Captions deserve a place for access and comprehension. Grades and hours saved are poor marketing promises.

**A break-even test.** At an illustrative 70 typed words/minute and 120 dictated words/minute, a 100-word draft leaves about 36 seconds for activation, review and correction. A 15-word reply leaves just 5.4 seconds. Measure personal rates and replace both assumptions. For translation, even 20 uses saving 6 seconds each would amount to 2 minutes a day. Frequency matters as much as speed.

## What to test next

The first version covers OCR, screen translation, microphone dictation and playback transcription. A follow-up experiment could pair a recent caption with an explicitly selected diagram and the session time. The user could mark the important parts of a lecture while listening and save just those excerpts. A mark would only reach back into an active session.

## Prove the gain

Use matched tasks of comparable difficulty. Alternate the usual workflow and the prototype, swap their order and use fresh examples to avoid recall. Include cold starts, corrections, rejected results and retries. Keep measurements opt-in, local and free of user content.

| Task | Trial | Primary outcome |
| --- | --- | --- |
| Dictation | 10 short replies and 10 longer drafts, split by language | Seconds to a reviewed, pasted draft and errors left in names or numbers |
| Translation | 10 selectable sentences and 10 image-only labels | Time to a correct interpretation, with exact matches for identifiers |
| Captions | Two comparable talks with five facts to recover per talk | Correct facts retrieved per minute, rewinds and skipped speech |
| Resources | Repeated 30-minute playbacks with and without captions, fixed brightness, power profile and volume | Incremental Wh for the whole laptop, live lag, CPU time and dropped audio |

Initial targets are a menu visible in 100 ms, warm short dictation ready within 1 second after stopping and settled captions within 2 seconds after a phrase, measured at the 95th percentile. Retain a shortcut if it reduces median task time by 20% without lowering correctness, or if it gives the user an accessibility benefit. These are proposed acceptance criteria.
