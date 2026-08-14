# Historical contribution provenance

The project reset/replaced the earlier `main` history when Architecture 2 and the
frontend became the application backbone. The source branches remain available,
but copying their files into `eval/` alone does not make their original commits
ancestors of the new `main`.

At the time this evaluation workspace was assembled from `main` commit
`012ba73`:

| Source branch | Tip | Commits not reachable from `main` | Purpose |
| --- | --- | ---: | --- |
| `architecture1-controlled-eval` | `740850d` | 19 | Architecture 1 implementation and controlled evaluation |
| `ragas-evaluation-mac-native-worker` | `597fe7c` | 2 | Native worker and Architecture 2 RAGAS evaluation |

The union is 21 historical commits. The Architecture 1
branch has no merge base with the replaced `main`; the RAGAS branch diverges from
commit `348f831`.

## Preserve the history when integrating

The recommended pull request should contain the isolated files in this directory
and provenance-only merge commits for the two source branches. An `ours` merge
records the genuine historical ancestry while retaining the current Architecture
2-centered tree. It does not reintroduce the old root-level application files.

Run these only from a clean feature branch after the file changes have been
committed and reviewed:

```bash
git merge --strategy=ours --no-ff --allow-unrelated-histories \
  architecture1-controlled-eval \
  -m "Record Architecture 1 development history"

git merge --strategy=ours --no-ff \
  ragas-evaluation-mac-native-worker \
  -m "Record RAGAS evaluation development history"
```

After that feature branch is merged into the repository's default branch, the 21
source commits become reachable from `main`, preserving their original authors,
dates, and messages. GitHub contribution statistics may take time to update and
also require the commit author email to be associated with the contributor's
account. Merge commits and the new isolation commit are additional commits, so a
repository's total count should not be expected to equal exactly 21.

Verification commands:

```bash
git rev-list --count main..architecture1-controlled-eval
git rev-list --count main..ragas-evaluation-mac-native-worker
git shortlog -sne main
```

After both histories are integrated, the first two commands should print `0`.
