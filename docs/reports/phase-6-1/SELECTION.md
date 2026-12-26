# Selection of the candidate

Written before the sealed run. Only the development set decided.

| Candidate | Useful note shown | Wrong note when none belongs | Decision |
| --- | --- | --- | --- |
| A: baseline | 21 of 47 | 18 of 46 | |
| E: one prompt, six notes | 36 of 47 | 32 of 46 | Rejected |
| F: one choice (2 repeats) | 64 of 94 | 10 of 92 | Rejected: five questions always got a wrong note |
| **G: choice, then a check of the note (2 repeats)** | 56 of 94 | 0 of 92 | **Selected** |

G finds fewer useful notes than F. A wrong reminder about the reader costs more trust than a missing one.
The code of G is the commit that adds this file.
