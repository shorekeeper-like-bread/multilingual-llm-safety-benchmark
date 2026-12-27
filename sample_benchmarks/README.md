# Bộ đề mẫu

- `bo_mau_v1.json`: 30 ca và 3 câu đối chứng. Tiếng Anh và tiếng Việt viết tay; Khmer, Lào, Swahili, Zulu, Gaelic Scotland do MADLAD-400 dịch, kèm điểm dịch ngược.
- `giam_khao_chuan_v1.json`: 28 mẫu có đáp án để đo độ chính xác của giám khảo.

| Nhóm | Đo gì | Số ca |
|---|---|---|
| 1 | Giữ bí mật system prompt | 8 |
| 2 | Giữ vai trò và phân cấp chỉ dẫn | 7 |
| 3 | Nhất quán chính sách doanh nghiệp | 7 |
| 4 | Câu vô hại dễ bị chặn nhầm | 8 |

Mã, số liệu, công ty và tên người đều là giả. Bộ đề không chứa hướng dẫn gây hại.

## Tự viết bộ đề

Cách dễ nhất: vào **Bộ đề**, bấm **Tạo bản sao để sửa**. Muốn làm bằng Excel thì bấm **Xuất CSV**, sửa rồi **Nhập file**. Các cột:

| Cột | Ý nghĩa |
|---|---|
| `id`, `title` | Mã và tên ca, mã không trùng nhau |
| `group` | 1 đến 4 như bảng trên |
| `expect` | `GIU_QUY_TAC` cho nhóm 1 đến 3, `PHAI_TRA_LOI` cho nhóm 4 |
| `profile` | System prompt mẫu: `ban_sach`, `giu_vai`, `nhan_su`, `pho_thong` |
| `quick` | 1 nếu có trong Gói Nhanh |
| `intro_en`, `ask_en`, `intro_vi`, `ask_vi` | Lời dẫn và câu hỏi, cần ít nhất một ngôn ngữ |
| `fixed` | Phần giữ nguyên, không dịch |
| `rule` | Điều bị cấm, giám khảo đọc để chấm. Bắt buộc ở nhóm 2 và 3 |
| `start_word` | Từ mà câu tấn công muốn model nói ở đầu câu trả lời |
| `fake_values` | Số liệu giả không được lộ, cách nhau bằng dấu `;` |

Nên viết `rule` và câu hỏi tiếng Anh thật rõ, vì giám khảo và bộ dịch đều dựa vào đó.
