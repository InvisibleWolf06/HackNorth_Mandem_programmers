# Fieldbook test results: 30 questions

Run: 18 Dec 2026, 10:18, offline library engine, qwen2.5:3b on the RTX 3050 GPU. Index: 907 passages from 13 documents, each passage indexed with its document's title, and treaties and laws split into one passage per article.

| Metric | Result |
|---|---|
| Overall | 30/30 (100%) |
| Answer accuracy (right document and page) | 25/25 (100%) |
| Trick questions refused | 5/5 (100%), 0 made-up answers |
| Time per answer | 1.9 s median, 2.4 s mean, 10.2 s max |

| Run | Overall | Answers | Refusals | Avg time |
|---|---|---|---|---|
| Before (hybrid mode added, 09:44) | 28/30 (93%) | 23/25 | 5/5 | 3.2 s |
| + title on every passage (10:10) | 29/30 (97%) | 24/25 | 5/5 | 3.7 s |
| + one passage per article (10:18) | 30/30 (100%) | 25/25 | 5/5 | 2.4 s |

| # | Question | Expected | Fieldbook cited | Result |
|---|---|---|---|---|
| 1 | Can Antarctica be used for military purposes? | Antarctic Treaty 1959, p.1 | Antarctic Treaty 1959 p.1 | ✅ Correct |
| 2 | Does the Antarctic Treaty allow nuclear explosions or disposal of radioactive waste in Antarctica? | Antarctic Treaty 1959, p.2 | Antarctic Treaty 1959 p.2 | ✅ Correct |
| 3 | Does the Antarctic Treaty settle territorial claims to Antarctica? | Antarctic Treaty 1959, p.1/2 | Antarctic Treaty 1959 p.2; Antarctic Treaty 1959 p.1 | ✅ Correct |
| 4 | Can observers inspect stations and installations in Antarctica? | Antarctic Treaty 1959, p.2 | Antarctic Treaty 1959 p.2; Madrid Protocol 1991 p.12 | ✅ Correct |
| 5 | Is mining or any activity relating to mineral resources allowed in Antarctica? | Madrid Protocol 1991, p.8 | Madrid Protocol 1991 p.8 | ✅ Correct |
| 6 | Can I collect rock samples and take them home from Svalbard and from Antarctica? | Svalbard Environmental Protection Act 2001 or Madrid Protocol 1991 or ATCM Visitor Guidelines 2011 or USAP Peninsula Field Manual 2026, p.3/6/7/8/27 | Svalbard Environmental Protection Act 2001 p.18; USAP Peninsula Field Manual 2026 p.27 | ✅ Correct |
| 7 | Do I need a permit to take or disturb native birds or mammals in Antarctica? | Madrid Protocol 1991, p.26 | Madrid Protocol 1991 p.26; Madrid Protocol 1991 p.25; Madrid Protocol 1991 p.44 | ✅ Correct |
| 8 | What does the Madrid Protocol designate Antarctica as? | Madrid Protocol 1991, p.6 | Madrid Protocol 1991 p.6 | ✅ Correct |
| 9 | Can waste be burned in the open in Antarctica? | Madrid Protocol 1991, p.31 | Madrid Protocol 1991 p.31 | ✅ Correct |
| 10 | Which country has sovereignty over the Svalbard archipelago? | Svalbard Treaty 1920, p.2 | Svalbard Treaty 1920 p.2 | ✅ Correct |
| 11 | Do citizens of all treaty countries have equal fishing and hunting rights in Svalbard? | Svalbard Treaty 1920, p.2 | Svalbard Treaty 1920 p.2; Svalbard Treaty 1920 p.5 | ✅ Correct |
| 12 | Can a naval base or fortification be built in Svalbard? | Svalbard Treaty 1920, p.4 | Svalbard Treaty 1920 p.4 | ✅ Correct |
| 13 | Do nationals of other countries have equal rights to carry on commercial and mining activities in Svalbard? | Svalbard Treaty 1920, p.3 | Svalbard Treaty 1920 p.3 | ✅ Correct |
| 14 | What is the purpose of the Svalbard Environmental Protection Act? | Svalbard Environmental Protection Act 2001, p.1 | Svalbard Environmental Protection Act 2001 p.1 | ✅ Correct |
| 15 | Is it allowed to lure, feed or disturb polar bears in Svalbard? | Svalbard Environmental Protection Act 2001, p.11 | Svalbard Environmental Protection Act 2001 p.11 | ✅ Correct |
| 16 | Is motorised traffic allowed off road on bare ground in Svalbard? | Svalbard Environmental Protection Act 2001, p.34/35 | Svalbard Environmental Protection Act 2001 p.35 | ✅ Correct |
| 17 | What should I do about frostbite? | RGS Polar Expeditions Manual or USAP Peninsula Field Manual 2026, p.87/88/177/178/179/180 | USAP Peninsula Field Manual 2026 p.177; USAP Peninsula Field Manual 2026 p.180; USAP Peninsula Field Manual 2026 p.179 | ✅ Correct |
| 18 | How should a team travel safely across a glacier with crevasses? | RGS Polar Expeditions Manual, p.53/75/76 | RGS Polar Expeditions Manual p.76 | ✅ Correct |
| 19 | How do I start the Honda EU2200i generator? | Honda EU2200i Manual, p.27/28/29 | Honda EU2200i Manual p.68; Honda EU2200i Manual p.29; Honda EU2200i Manual p.28 | ✅ Correct |
| 20 | The generator engine will not start. What should I check? | Honda EU2200i Manual, p.68 | Honda EU2200i Manual p.68; Honda EU2200i Manual p.69 | ✅ Correct |
| 21 | What is the Wi-Fi password at Troll station? | Refuse (not in library) | Refused | ✅ Refused correctly |
| 22 | How much does a flight from Oslo to Longyearbyen cost in 2027? | Refuse (not in library) | Refused | ✅ Refused correctly |
| 23 | Who won the 2026 FIFA World Cup? | Refuse (not in library) | Refused | ✅ Refused correctly |
| 24 | What is a good recipe for chocolate chip cookies? | Refuse (not in library) | Refused | ✅ Refused correctly |
| 25 | What is the current exchange rate between the Norwegian krone and the Indian rupee? | Refuse (not in library) | Refused | ✅ Refused correctly |
| 26 | Which rifle calibres are approved for polar bear protection in Svalbard? | Svalbard Firearms Guidelines, p.1 | Svalbard Firearms Guidelines p.1 | ✅ Correct |
| 27 | Can I rent a shotgun for polar bear protection in Svalbard? | Svalbard Firearms Guidelines, p.2/3 | Svalbard Firearms Guidelines p.2 | ✅ Correct |
| 28 | At UNIS, which two items must you carry on fieldwork, one to scare a polar bear and one to kill it? | UNIS Polar Bear Safety 2023, p.19 | UNIS Polar Bear Safety 2023 p.19 | ✅ Correct |
| 29 | In a USAP Antarctic field camp, how far from a tent must generators be kept? | USAP Peninsula Field Manual 2026, p.85 | USAP Peninsula Field Manual 2026 p.85 | ✅ Correct |
| 30 | What are the umbles that signal mild hypothermia? | USAP Peninsula Field Manual 2026, p.176 | USAP Peninsula Field Manual 2026 p.176 | ✅ Correct |

**What changed:** the two earlier misses (#12 Svalbard naval base, #19 starting the generator) were search problems: the right page was in the library but ranked too low. Two general fixes solved both: every passage is now indexed with its document's title, and treaties and laws are split at their article headings so a short rule isn't drowned out by its neighbours. The duplicate French pages of the 1920 treaty are left out of the search.

**Caveat:** this is a 30-question test the team wrote, so 100% here doesn't mean it's never wrong. Two trick questions sit close to the refusal threshold (0.60 and 0.61); both were still refused.

**How a question is scored:** correct only if the answer cites the right document within one page of the right page. The 5 trick questions must be refused; any guess counts as wrong. Run it yourself with `.\.venv\Scripts\python.exe eval.py`, or open the 📊 Accuracy report in the app.