# samosaChaat

An open-source chat assistant that runs on its own language model. The repository holds the whole
thing: the model's training code, the GPU server that runs it, the web app, and the infrastructure.

Try it at [samosachaat.art](https://samosachaat.art). The weights are on
[Hugging Face](https://huggingface.co/ManmohanSharma/nanochat-d24).

Made by [Manmohan Sharma](https://github.com/manmohan659). The model and training code began as
[nanochat](https://github.com/karpathy/nanochat) by Andrej Karpathy; see [Credits](#credits).

## The model

- 1.38 billion parameters in 24 layers, with its own 32,768-token vocabulary.
- Pretrained from scratch on about 5.84 billion tokens of web text, then trained further on maths,
  science and code, and finally on conversations.
- Reasons before answering when asked to, and can use a calculator and web search.
- Works with about 4,000 tokens at once, counting the conversation and the reply together.

It is a small model. It invents facts at times, slips on longer sums, and is close to guessing on
public multiple-choice tests such as MMLU and ARC, so check anything that matters. How it is scored is
described in [evals/serving_baseline](evals/serving_baseline/README.md), and the plan for improving it
is in [TRAINING_ROADMAP.md](TRAINING_ROADMAP.md).

## What is in here

| Folder | What it holds |
| --- | --- |
| `services/frontend` | Next.js web app: chat screen, themes and sign-in |
| `services/auth` | Google and GitHub sign-in, and sessions |
| `services/chat-api` | Conversations, message history and streaming |
| `services/inference` | Passes chat requests on to the GPU server |
| `modal` | GPU server, and the bounded training and evaluation jobs |
| `nanochat`, `scripts`, `tasks`, `runs` | Model, tokenizer, training and evaluation code |
| `evals`, `tests` | Evaluation sets, and tests for the model and serving code |
| `contracts`, `db` | API contracts and PostgreSQL migrations |
| `helm`, `terraform` | The earlier AWS (EKS) deployment, kept for reference |

## Run it locally

You need Docker.

```bash
cp .env.example .env          # then replace the placeholder secrets
bash scripts/local-dev.sh     # builds and starts everything
bash scripts/seed-db.sh       # optional: adds sample data
```

The app opens at [localhost:3000](http://localhost:3000). No model runs locally: set
`INFERENCE_SERVICE_URL` to a GPU server you have deployed from `modal/serve.py`.

## Read more

- [Deploying to Railway](docs/railway-deployment.md), which is how the live site runs
- [Security and abuse limits](docs/security-hardening.md)
- [Answer formats: tables, charts and cards](docs/answer-formats.md)
- [Training with nanochat](docs/nanochat-training.md), from pretraining to a chat model
- [AWS architecture](docs/aws-eks-architecture-retained.md)

## Credits

samosaChaat grew out of [karpathy/nanochat](https://github.com/karpathy/nanochat), taken in March 2026.
The core of the model, optimizer, tokenizer and pretraining code is still largely Andrej Karpathy's and
the nanochat contributors' work, including the copies in `services/inference/src/engine` and the
inference version in `modal/_model.py`. The web app, the auth and chat services, the GPU server, the tool use
and the infrastructure were built for samosaChaat.

## License

[MIT](LICENSE). The copyright notice for nanochat stays in place, as its licence requires.
