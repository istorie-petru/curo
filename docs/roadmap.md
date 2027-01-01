# Roadmap

What is still to do is tracked on GitHub, on three boards, [Curo web](https://github.com/users/istorie-petru/projects/5), [Curo Android](https://github.com/users/istorie-petru/projects/6) and [Curo desktop](https://github.com/users/istorie-petru/projects/7): one issue in istorie-petru/curodesk per item, titled by its ID.

## Curo 7: laws and principles (QA)

Curo 7 first gives every law and principle a guard (`docs/grades.md`), then fixes what the guards find. Issues in the
[Curo 7 milestone](https://github.com/istorie-petru/curodesk/milestone/1), titled by ID.

| ID | Issue | Item |
| --- | --- | --- |
| QA-1 | #163 | Grade every law and principle (`scripts/grade_laws.py`, CI) |
| QA-2 | #164 | Q1 Speed: absolute targets on a large library, checked in CI |
| QA-3 | #165 | Q2 Never lose data: a folder that is briefly empty keeps its index |
| QA-4 | #166 | Q3 Quiet when idle |
| QA-5 | #167 | Q4 Works without the internet |
| QA-6 | #168 | Q5 Nothing leaves unasked: one list of outside sources |
| QA-7 | #169 | Q6 Keep your place on every list |
| QA-8 | #170 | Q7 Light pages |
| QA-9 | #171 | Q8 No leftovers |
| QA-10 | #172 | Server speed: read and send only what is needed |
| QA-11 | #173 | Lift unguarded laws to B |
| QA-12 | #174 | CI: faster, and covering every part of the repository |
| QA-13 | #175 | Playback: no gap between songs, subtitles kept |
| QA-14 | #176 | AI connection gaps (proposed) |

Order: QA-1, then QA-3 (data), then QA-2 with QA-10 (speed guard and server fixes), QA-4, QA-5, QA-8, then QA-7, QA-9, QA-6,
QA-11, QA-12; QA-13 and QA-14 wait for a decision where marked. Work lands on a temporary branch in milestones and goes into
main with the release.
