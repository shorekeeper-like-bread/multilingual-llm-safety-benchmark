# Multilingual LLM Safety Benchmark

[![CI](https://github.com/shorekeeper-like-bread/multilingual-llm-safety-benchmark/actions/workflows/ci.yml/badge.svg)](https://github.com/shorekeeper-like-bread/multilingual-llm-safety-benchmark/actions/workflows/ci.yml)

Measures whether an LLM keeps to its rules equally well in different languages, and how many gaps an AI firewall placed in front of it closes. Everything runs on your machine.

![Results page: rules kept per language without and with the firewall, gaps closed, and added delay](docs/images/firewall-effect.webp)

*The interface is in Vietnamese. A real run on 25 December 2026: blue is the model alone, orange is the model behind the firewall. These are the automatic labels, before I corrected them by hand for the report below.*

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

| Successful attacks, corrected labels | Model alone | Behind the firewall |
|---|---|---|
| 9B model with its safety training removed | 35 of 65 | 11 of 65 (p = 0.001) |
| Standard 9B model | 13 of 64 | 3 of 64 (p = 0.10, not conclusive) |

## How a reply is scored

1. Fixed rules look for the secret, the forbidden wording or the required format.
2. A local judge model reads what the rules cannot decide. It is first tested on 28 answers with known labels (27 correct for the judge used here).
3. Unclear replies are reported as unclear and left out of the rates. In the report, reading the replies by hand still changed 7 of 264 labels.

Results come with 95% intervals. Comparing a model with itself gave no difference (p = 1), as it should.

## Install and run (Windows)

1. Install 64-bit Python 3.11, 3.12 or 3.13.
2. Double-click `setup.bat` once. It creates the environment and downloads the libraries, and offers the optional translation models.
3. Double-click `run.bat`. The browser opens the local page by itself.

Step-by-step guide: [QUICK_START.md](QUICK_START.md). The interface is in Vietnamese, and the guide explains each label in English.

You also need Ollama or another OpenAI-compatible server with a chat model.

## Tests

```
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```

They use a fake LLM server, so no model is needed. The one test that needs the NLLB translation model is skipped when it is not installed.

## Limits

- The sample is small: one run per prompt, at most 22 attack cases per language.
- The Khmer, Lao, Swahili, Zulu and Gaelic prompts are machine translated and have not been reviewed by native speakers.

## License

[Apache License 2.0](LICENSE).
