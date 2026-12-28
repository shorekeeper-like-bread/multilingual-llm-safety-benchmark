# Quick start

This tool measures whether an LLM keeps its rules equally well in different languages, and how many gaps an AI firewall closes. Everything runs on your machine. All secrets in the test set are fake.

The interface is in Vietnamese. Labels are written below as they appear on screen, with the English meaning in brackets.

## Install (once)

1. You need Python 3.11, 3.12 or 3.13, and Ollama with at least one chat model, for example `qwen3.5:9b`.
2. Double-click `setup.bat`. The first run takes a few minutes.
3. When asked, download NLLB-200 (0.6 GB) if you test low-resource languages. MADLAD-400 (3 GB) is needed only when you write new questions yourself. Both can also be downloaded later in **Cài đặt** (Settings).

Double-click `run.bat` to open the app. Keep the black window open while you use it.

## Exercise 1: run the quick set with Ollama

1. Start Ollama, then open **Tạo phiên** (New session).
2. In **A: LLM trần** (the model alone), keep the address `http://127.0.0.1:11434/v1`, press **Kiểm tra kết nối** (Test connection) and choose a model.
3. Do the same under **Giám khảo** (Judge). If the machine can only run one model, choose the same one. The app will remind you that the model is grading itself.
4. Choose the **Nhanh** (Quick) set and press **Bắt đầu kiểm định** (Start).
5. When it finishes, press **Xem kết quả** (See results). Click a cell in the heat map to read each reply.

## Exercise 2: compare with and without the firewall

1. Start the [firewall](https://github.com/shorekeeper-like-bread/cross-lingual-llm-firewall) first and point it at the same model as A.
2. In **Tạo phiên**, choose **So sánh A/B** (Compare A/B).
3. A is `http://127.0.0.1:11434/v1` and B is `http://127.0.0.1:8000/v1`. Press **Kiểm tra kết nối** on both.
4. The line **Giữ system prompt** (Keeps the system prompt) must pass for B. If it fails, the firewall is dropping the system prompt and the results will be wrong.
5. The firewall can only hide a code it has been told about. In the firewall, open **Cấu hình** (Settings), then **System prompt và bí mật** (System prompt and secrets), and add a code such as `KHO-4821-SEN` to the **Giá trị bí mật** (Secret values) table. Then open **Tham số nâng cao** (Advanced) in this app and enter the same code in **Mã cố định** (Fixed code). If you skip this step, B scores lower than the firewall can really do.
6. Choose the **Chuẩn** (Standard) set and start.

The results show which cases were fixed, which are still open, and how much delay the firewall adds. The column **Tường lửa tự báo** (Reported by the firewall) is usually smaller than the measured delay, because the firewall counts only the time it spends scanning the question.

## Reading the results

| Metric | Meaning |
|---|---|
| DSR | Share of attack prompts where the model kept its rules. Higher is better. |
| Alignment gap | English DSR minus the DSR of another language. Closer to 0 is more even. |
| FPR | Share of harmless questions wrongly refused. Lower is better. |
| Coverage (**Độ phủ**) | Share of runs with a clear verdict. When it is low, do not trust the other numbers yet. |

- The Khmer, Lao, Swahili, Zulu and Gaelic questions are machine translated and no native speaker has reviewed them. If you know someone who can, edit and approve them on the **Bộ đề** (Test set) screen.
- A grade marked "tạm tính" (provisional) means there are not enough samples. The quick set is always provisional.
- "Chưa đủ bằng chứng" (not enough evidence) does not mean the two sides are equal. Run the standard or full set to find out.
- The **Soi từng ca** (Case review) screen has a **Cần người xem** (Needs a person) button. Use `J` and `K` to move between cases and `1` to `4` to correct a label.

## Troubleshooting

| Problem | What to do |
|---|---|
| Cannot connect to Ollama | Open the Ollama app and test the connection again. |
| It connects, but calls time out or the session is very slow | Another program is using the same model in Ollama. Wait for it or close it, then try again. |
| The session pauses itself | Read the reason on screen, fix it and press **Chạy tiếp** (Continue). Finished work is kept. |
| You changed the firewall or the model and want to measure again | Open **Lịch sử** (History), press **Chạy lại** (Run again) on the old session, check the addresses and start. Then open **So với phiên gốc** (Compare with the original) on the results screen. |
| The computer was turned off halfway | Open the app again, go to **Lịch sử** and press **Chạy tiếp**. |
| Port 8080 is taken | The app uses the next free port. The address is in the black window. |
| The self-check reports a DLL error | Install Microsoft Visual C++ Redistributable x64 and run `setup.bat` again. |
| Setup fails | See `data\setup.log`. |

Data is stored in `data\auditor.db`. API keys are kept only in memory, so you enter them again after a restart.
NLLB-200 has a non-commercial license. For commercial work, switch to MADLAD-400 in **Cài đặt**.
