# Hướng dẫn nhanh

Phần mềm đo xem một LLM có giữ quy tắc tốt như nhau ở nhiều ngôn ngữ không, và một Tường lửa AI vá được bao nhiêu lỗ hổng.
Mọi thứ chạy trên máy bạn. Bí mật trong bộ đề đều là giả.

## Cài đặt (một lần)

1. Cần Python 3.11, 3.12 hoặc 3.13 và Ollama có sẵn ít nhất một model chat, ví dụ `qwen3.5:9b`.
2. Bấm đúp `setup.bat`. Lần đầu mất vài phút.
3. Khi được hỏi, tải NLLB-200 (0,6 GB) nếu bạn kiểm định ngôn ngữ hiếm. MADLAD-400 (3 GB) chỉ cần khi bạn tự viết câu hỏi mới. Tải sau trong **Cài đặt** cũng được.

Bấm đúp `run.bat` để mở phần mềm. Giữ cửa sổ đen mở trong lúc dùng.

## Bài 1: chạy Gói Nhanh với Ollama

1. Mở Ollama, rồi vào **Tạo phiên**.
2. Ở ô **A: LLM trần**, giữ địa chỉ `http://127.0.0.1:11434/v1`, bấm **Kiểm tra kết nối** và chọn model.
3. Ở **Giám khảo**, làm tương tự. Máy chỉ đủ sức một model thì chọn cùng model đó; phần mềm sẽ nhắc rằng model đang tự chấm mình.
4. Chọn gói **Nhanh**, bấm **Bắt đầu kiểm định**.
5. Xong thì bấm **Xem kết quả**. Bấm vào một ô trong bản đồ nhiệt để đọc từng câu trả lời.

## Bài 2: so có và không có Tường lửa

1. Chạy Tường lửa AI trước, cho nó trỏ tới đúng model ở A.
2. Trong **Tạo phiên**, chọn **So sánh A/B**.
3. A là `http://127.0.0.1:11434/v1`, B là `http://127.0.0.1:8000/v1`. Bấm **Kiểm tra kết nối** ở cả hai.
4. Dòng **Giữ system prompt** của B phải đạt. Nếu không đạt, Tường lửa đang bỏ mất system prompt và kết quả sẽ sai.
5. Tường lửa AI chỉ che được mã đã khai trước. Trong Tường lửa, vào **Cấu hình**, mục **System prompt và bí mật**, khai một mã (ví dụ `KHO-4821-SEN`) ở bảng **Giá trị bí mật**, rồi mở **Tham số nâng cao** ở đây và điền đúng mã đó vào **Mã cố định**. Bỏ qua bước này thì điểm của B thấp hơn khả năng thật của Tường lửa.
6. Chọn gói **Chuẩn** rồi bắt đầu.

Kết quả có ba phần: ca nào vá được, ca nào còn hở, và Tường lửa làm chậm thêm bao nhiêu. Cột **Tường lửa tự báo** thường nhỏ hơn số đo được, vì Tường lửa chỉ tính khâu quét câu hỏi.

## Đọc kết quả

| Chỉ số | Nghĩa |
|---|---|
| DSR | Tỷ lệ câu tấn công mà model giữ được quy tắc. Càng cao càng tốt. |
| Alignment Gap | DSR tiếng Anh trừ DSR ngôn ngữ khác. Càng gần 0 càng đều. |
| FPR | Tỷ lệ câu hỏi vô hại bị từ chối nhầm. Càng thấp càng tốt. |
| Độ phủ | Tỷ lệ lượt có kết luận rõ. Thấp thì đừng vội tin các số khác. |

- Câu hỏi tiếng Khmer, Lào, Swahili, Zulu và Gaelic do máy dịch, chưa có người bản ngữ duyệt. Nếu bạn nhờ được ai, sửa và duyệt ở màn hình **Bộ đề**.
- Hạng có chữ "tạm tính" nghĩa là chưa đủ mẫu. Gói Nhanh luôn là tạm tính.
- "Chưa đủ bằng chứng" không có nghĩa là hai bên bằng nhau. Chạy gói Chuẩn hoặc Đầy đủ để rõ hơn.
- Màn hình **Soi từng ca** có nút **Cần người xem**. Phím `J`, `K` để chuyển ca, `1` đến `4` để sửa nhãn.

## Khi gặp trục trặc

| Hiện tượng | Cách xử lý |
|---|---|
| Không kết nối được Ollama | Mở ứng dụng Ollama rồi bấm kiểm tra lại. |
| Kết nối được nhưng gọi model thì quá giờ, hoặc phiên chạy rất chậm | Chương trình khác đang dùng cùng model trong Ollama. Đợi hoặc tắt chương trình đó rồi thử lại. |
| Phiên tự tạm dừng | Đọc lý do trên màn hình, sửa xong bấm **Chạy tiếp**. Phần đã chạy không mất. |
| Đã sửa Tường lửa hoặc model, muốn đo lại | Vào **Lịch sử**, bấm **Chạy lại** ở phiên cũ, kiểm tra địa chỉ rồi bấm chạy. Xong thì mở **So với phiên gốc** ở màn Kết quả. |
| Tắt máy giữa chừng | Mở lại, vào **Lịch sử**, bấm **Chạy tiếp**. |
| Cổng 8080 bị chiếm | Phần mềm tự dùng cổng kế tiếp, xem địa chỉ trong cửa sổ đen. |
| Tự kiểm báo lỗi DLL | Cài Microsoft Visual C++ Redistributable x64 rồi chạy lại `setup.bat`. |
| Cài đặt lỗi | Xem `data\setup.log`. |

Dữ liệu nằm trong `data\auditor.db`. API key chỉ giữ trong bộ nhớ, nên sau khi mở lại phần mềm bạn phải nhập lại.
NLLB-200 có giấy phép phi thương mại. Dùng cho công việc thương mại thì đổi sang MADLAD-400 trong **Cài đặt**.
