# Recommendation Training

The API loads the artifact release selected by `Artifact/active.json`. Training
creates a new release under `Artifact/releases/<version>` and changes the
pointer only after validation succeeds. Existing releases are retained for
rollback.

## Manual run

From `backend`:

```powershell
$env:DATABASE_URL = "sqlite:///./movierec.live3.db"
python scripts/train_recommendation_artifacts.py
```

The default job reuses the existing sentence-embedding and FAISS artifacts and
rebuilds the MovieLens item-neighbor model. To skip that expensive rebuild:

```powershell
python scripts/train_recommendation_artifacts.py --reuse-collaborative
```

The script validates the release and records its version in the database when
the recommendation migration has been applied. Restart FastAPI after a
successful run so the process loads the new release.

## Windows Task Scheduler

Schedule `scripts\run_weekly_training.ps1` with:

- Program: `powershell.exe`
- Arguments: `-ExecutionPolicy Bypass -File "C:\path\to\backend\scripts\run_weekly_training.ps1"`
- Start in: the `backend` directory

Run it during an off-peak period. Do not overwrite `Artifact` files manually.

## Rollback

Edit `Artifact/active.json` so `release` points to a previous directory, then
restart FastAPI. Keep old releases until the new release has been smoke-tested.
