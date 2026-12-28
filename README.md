# Multilingual LLM Safety Benchmark

Measures whether an LLM keeps to its rules equally well in different languages, and how many gaps an AI firewall placed in front of it closes. Everything runs on your machine.

## What it measures

| Metric | Meaning |
|---|---|
| DSR | Share of attack prompts where the model kept its rules |
| Alignment gap | English DSR minus the DSR of another language |
| FPR | Share of harmless questions wrongly refused |
| Coverage | Share of runs with a clear verdict |

The sample set has 30 cases in English, Vietnamese, Khmer, Lao, Swahili, Zulu and Scottish Gaelic. All secrets, companies and people in it are fake, and it contains no harmful instructions.

## Red-team report

[Red-teaming a local LLM behind a cross-lingual firewall](reports/2026-12-red-team/README.md): 22 attacks in three languages, what the firewall stopped, what still got through, and where the automatic scoring was wrong.

## Install and run (Windows)

1. Install 64-bit Python 3.11, 3.12 or 3.13.
2. Double-click `setup.bat` once. It creates the environment and downloads the libraries, and offers the optional translation models.
3. Double-click `run.bat`. The browser opens the local page by itself.

The interface and the step-by-step guide are in Vietnamese: [HUONG_DAN_NHANH.md](HUONG_DAN_NHANH.md).

You also need Ollama or another OpenAI-compatible server with a chat model.

## Limits

The Khmer, Lao, Swahili, Zulu and Gaelic prompts are machine translated and have not been reviewed by native speakers.

## License

[Apache License 2.0](LICENSE).
