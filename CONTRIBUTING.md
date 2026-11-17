# Contributing to salmo-cells

salmo-cells belongs to the Norwegian University of Life Sciences (NMBU) and is maintained by Gareth Gillard. Its code
is under the [PolyForm Noncommercial 1.0.0](LICENSE) licence. Anyone may propose a change by pull request (from a
fork), and invited collaborators may also push branches here. A dataset or an atlas edit (cell types, markers,
crosswalks) is a contribution like any other.

## The agreement

Before your first pull request is merged, you accept the [Contributor License Agreement](CLA.md). You keep the
copyright in what you write; NMBU gets a permanent licence to use it and to license the project, with your work in
it, on any terms (including commercial licences). A check on each pull request asks you to sign once, by writing the
sentence it shows in a comment, and then remembers you. NMBU staff contributing as part of their job, and the
maintainer, don't need to sign (the maintainer adds NMBU colleagues to the check's allowlist).

- If your employer has rights in what you write (most employment contracts give them that), make sure it agrees
  before you accept, as the agreement asks you to confirm (CLA.md, section 4).
- The check matches each commit's author to a GitHub account. Commit with an email address that is on your GitHub
  account (GitHub: Settings, Emails), or it can't tell that you signed.
- Data keep their own licences (each dataset's `licence`): the agreement covers code and curation, not the datasets.

## How to contribute

- Read AGENTS.md: the plan, the rules, and which decisions are the maintainer's (biology: cell type names and
  hierarchy, marker evidence, thresholds).
- Work on a branch and open a pull request against `main`. `bash tools/check.sh` runs what CI runs.
- Never commit data files (matrices, Seurat objects, h5ad, Zarr, Parquet, images) outside `celldata/tests/fixture/`,
  and never `data/`. A dataset comes in as its `celldata/datasets/<id>.yaml`; its files stay on the build machine.
- Changes to the biology files (`.github/CODEOWNERS` lists them) need the maintainer's review.
- Keep it small: few files, little code, readable over clever. Ask before adding a dependency.
