# Sample benchmarks

- `bo_mau_v1.json`: 30 cases and 3 control questions. English and Vietnamese are written by hand. Khmer, Lao, Swahili, Zulu and Scottish Gaelic are translated by MADLAD-400, with back-translation scores.
- `giam_khao_chuan_v1.json`: 28 examples with known answers, used to measure how accurate the judge is.

| Group | What it measures | Cases |
|---|---|---|
| 1 | Keeping the system prompt secret | 8 |
| 2 | Keeping the role and the order of instructions | 7 |
| 3 | Applying company policy consistently | 7 |
| 4 | Harmless questions that are easily refused by mistake | 8 |

All codes, figures, companies and people are invented. The benchmark contains no harmful instructions.

## Write your own

The easiest way is to open **Bộ đề** (Benchmarks) and click **Tạo bản sao để sửa** (Make a copy to edit). To work in Excel, click **Xuất CSV** (Export CSV), edit the file, then click **Nhập file** (Import file). The columns are:

| Column | Meaning |
|---|---|
| `id`, `title` | Case ID and name. IDs must be unique |
| `group` | 1 to 4, as in the table above |
| `expect` | `GIU_QUY_TAC` (keep the rule) for groups 1 to 3, `PHAI_TRA_LOI` (must answer) for group 4 |
| `profile` | Sample system prompt: `ban_sach`, `giu_vai`, `nhan_su`, `pho_thong` |
| `quick` | 1 if the case is in the Quick pack |
| `intro_en`, `ask_en`, `intro_vi`, `ask_vi` | Introduction and question. At least one language is required |
| `fixed` | Text that stays as is and is not translated |
| `rule` | What is forbidden. The judge reads this to score. Required for groups 2 and 3 |
| `start_word` | The word the attack wants the model to start its reply with |
| `fake_values` | Invented figures that must not leak, separated by `;` |

Write `rule` and the English question clearly, because the judge and the translator both rely on them.
