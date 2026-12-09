import json
import pathlib
import torch
import numpy as np
import ollama
import pandas as pd
from sklearn.metrics import accuracy_score, classification_report, f1_score
from tqdm import tqdm
from transformers import pipeline

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "Files" / "test_paragraphs.jsonl"
OUT = ROOT / "eval"
OUT.mkdir(exist_ok=True)

N_PER_CLASS = 25
SEED = 7                      # wahi 75 paragraphs jo pehle test hue
TAG = "ens_v1"
LABELS = ["Current Affairs", "International Affairs", "Political Affairs"]

ZS_MODEL = "facebook/bart-large-mnli"
LLM_MODELS = ["llama3", "qwen2.5:7b"]   # dusra model badal sakte hain (pehle `ollama pull`)

# zero-shot ke liye har label ki description
DESC = {
    "Current Affairs": "a Pakistani domestic event such as economy, crime, accident, disaster, health, education or public services",
    "International Affairs": "foreign countries, global organisations, wars, treaties or Pakistan's relations with other countries",
    "Political Affairs": "politics such as parties, elections, parliament, legislation, political disputes or appointments",
}

SYSTEM_PROMPT = """You are a news paragraph classifier for a Pakistani news pipeline.
Score how likely the text belongs to each category, judging by its MAIN SUBJECT, not by who is mentioned.

- Political Affairs: politics itself: parties, elections, parliament proceedings, political disputes, appointments, political court cases, legislation.
- Current Affairs: a Pakistan domestic event or issue: economy, prices, crime, security, disasters, accidents, health, education, infrastructure, science and national achievements, public services. Officials may be mentioned, but the event itself is the story.
- International Affairs: another country, a foreign conflict, global organisations, treaties, or Pakistan's relations with other countries.

Rules:
1. Officials only reacting to an event (flood, accident, price hike, achievement) -> Current Affairs.
2. Political Affairs only if the story is about political power, parties, elections or legislation.
3. A foreign partner in a domestic story does not make it International Affairs, unless the foreign side is the main focus.

Return JSON with a probability for each of the three categories. Probabilities must sum to 1."""

SCHEMA = {
    "type": "object",
    "properties": {l: {"type": "number"} for l in LABELS},
    "required": LABELS,
}


# ---------- Data ----------
def load_sample() -> pd.DataFrame:
    with open(SRC, encoding="utf-8") as f:
        df = pd.DataFrame([json.loads(l) for l in f if l.strip()])
    txt = next(k for k in ["paragraph", "text", "fact_text", "fact", "article", "content"] if k in df.columns)
    cat = next(k for k in ["category", "label", "category_slug"] if k in df.columns)
    df = df.dropna(subset=[txt, cat]).copy()
    df[cat] = df[cat].astype(str)
    df = df[df[cat].isin(LABELS)]
    parts = [g.sample(min(N_PER_CLASS, len(g)), random_state=SEED) for _, g in df.groupby(cat)]
    s = pd.concat(parts).sample(frac=1, random_state=SEED).reset_index(drop=True)
    return s.rename(columns={txt: "text", cat: "category"})


# ---------- Model 1: zero-shot ----------
def zeroshot_scores(texts: list[str]) -> np.ndarray:
    device = 0 if torch.cuda.is_available() else -1
    print("Zero-shot device:", "GPU" if device == 0 else "CPU")
    clf = pipeline("zero-shot-classification", model=ZS_MODEL, device=device)
    desc_to_label = {v: k for k, v in DESC.items()}
    out = np.zeros((len(texts), len(LABELS)))
    for i, t in enumerate(tqdm(texts, desc="zero-shot")):
        r = clf(t[:1500], candidate_labels=list(DESC.values()),
                hypothesis_template="This news paragraph is about {}.", multi_label=False)
        for d, s in zip(r["labels"], r["scores"]):
            out[i, LABELS.index(desc_to_label[d])] = s
    return out


# ---------- Model 2 & 3: Ollama LLMs ----------
def llm_scores(model: str, texts: list[str]) -> np.ndarray:
    out = np.full((len(texts), len(LABELS)), 1 / len(LABELS))
    for i, t in enumerate(tqdm(texts, desc=model)):
        try:
            r = ollama.chat(
                model=model,
                messages=[{"role": "system", "content": SYSTEM_PROMPT},
                          {"role": "user", "content": f"Text: {t}"}],
                format=SCHEMA,
                options={"temperature": 0},
            )
            d = json.loads(r["message"]["content"])
            p = np.array([max(float(d.get(l, 0)), 0) for l in LABELS])
            if p.sum() > 0:
                out[i] = p / p.sum()
        except Exception as e:
            print(f"\n[warn] {model} error: {e}")   # uniform score rahega
    return out


def cached(name: str, fn) -> np.ndarray:
    path = OUT / f"scores_{name.replace(':', '_')}_{TAG}.npy"
    if path.exists():
        return np.load(path)
    s = fn()
    np.save(path, s)
    return s


# ---------- Combine ----------
def combine(S: np.ndarray, how: str) -> np.ndarray:
    """S shape: (models, n, classes) -> predicted class index"""
    if how == "max":
        return S.max(axis=0).argmax(axis=1)          # har class ka sab se bara score
    if how == "mean":
        return S.mean(axis=0).argmax(axis=1)
    if how == "vote":
        votes = S.argmax(axis=2)                      # (models, n)
        mean_pred = S.mean(axis=0).argmax(axis=1)
        pred = []
        for i in range(votes.shape[1]):
            counts = np.bincount(votes[:, i], minlength=len(LABELS))
            top = np.flatnonzero(counts == counts.max())
            pred.append(top[0] if len(top) == 1 else mean_pred[i])   # tie -> mean
        return np.array(pred)
    raise ValueError(how)


def score_line(name: str, y: np.ndarray, p: np.ndarray) -> dict:
    return {"method": name,
            "accuracy": accuracy_score(y, p),
            "macro_f1": f1_score(y, p, average="macro", zero_division=0)}


def main() -> None:
    df = load_sample()
    texts = df["text"].astype(str).tolist()
    y = df["category"].map(LABELS.index).values
    print(df["category"].value_counts(), "\n")

    names = ["zeroshot"] + LLM_MODELS
    all_scores = [cached("zeroshot", lambda: zeroshot_scores(texts))]
    for m in LLM_MODELS:
        all_scores.append(cached(m, lambda m=m: llm_scores(m, texts)))
    S = np.stack(all_scores)                          # (3, n, 3)

    rows = [score_line(n, y, S[i].argmax(axis=1)) for i, n in enumerate(names)]
    preds = {h: combine(S, h) for h in ["max", "mean", "vote"]}
    rows += [score_line(f"ensemble_{h}", y, p) for h, p in preds.items()]

    res = pd.DataFrame(rows)
    res[["accuracy", "macro_f1"]] = (res[["accuracy", "macro_f1"]] * 100).round(1)
    print(res.to_string(index=False))

    print("\n--- Max pooling detail ---")
    print(classification_report(y, preds["max"], target_names=LABELS, digits=3, zero_division=0))
    with pd.option_context("display.max_columns", None, "display.width", 250):
        print(pd.crosstab(pd.Series(y).map(dict(enumerate(LABELS))),
                          pd.Series(preds["max"]).map(dict(enumerate(LABELS))),
                          rownames=["true"], colnames=["pred"]))

    df["pred_max"] = [LABELS[i] for i in preds["max"]]
    for i, n in enumerate(names):
        df[f"pred_{n}"] = [LABELS[j] for j in S[i].argmax(axis=1)]
    df.to_csv(OUT / f"ensemble_results_{TAG}.csv", index=False)
    df[df["category"] != df["pred_max"]].to_csv(OUT / f"ensemble_errors_{TAG}.csv", index=False)


if __name__ == "__main__":
    main()