# salmo-cells on salmobase: brief (2026-11-30)

G, 2026-11-30: "The plan will be to host the data on salmobase, and also release there a docker image there so this can
be picked up and deployed on the salmobase server", then: "Serve the datafiles on salmobase, but have a docker image as
a github release, the same way as salmo-snp does it." This brief is for whoever publishes the data and installs the
portal on salmobase's server: G, or a chat on Orion over SSH, as for salmo-snp. Read [../AGENTS.md](../AGENTS.md)
first. The portal has not run on salmobase's server yet. It was tried on a stand-in of the server ("What was tried",
below).

salmo-snp's portal joins salmobase the same way and was planned first. Its
[docs/SALMOBASE.md](https://github.com/garethgillard/salmo-snp/blob/main/docs/SALMOBASE.md) says how salmobase itself
runs (a Docker Compose project; Apache inside its `app` container). Its read-only survey of the server
(`snpportal/deploy/survey.sh`) finds the values the `.env` below needs; the two portals use the same ones.

## What goes where

| What | Where |
|---|---|
| The data root (`celldata publish`): `catalog.json`, `genes/`, `atlas/`, `datasets/`, `projects/` | salmobase's datafiles, `datasets/salmo-cells/data/`: https://salmobase.org/datafiles/datasets/salmo-cells/data/ |
| The portal's image, one file per version (`salmo-cells-<version>.docker.tar.gz`, about 77 MB, with its `.sha256`), and what runs it there (`compose.salmobase.yml`, `salmobase.sh`) | The GitHub Release of the version's tag: https://github.com/garethgillard/salmo-cells/releases (private while the repository is) |

- **The pages** are at `https://salmobase.org/cells/`. The portal is a container of its own, in a compose project of
  its own, on salmobase's network as `cells`. One block in salmobase's Apache file sends `/cells` to it (below). It
  starts, updates and stops without touching salmobase's containers.
- **The data** is fetched by the browser from salmobase's Apache, as salmobase's other datafiles are: byte ranges, no
  compression on the fly, which is what the explorer needs (checked on the live site, 2026-11-30). The container
  reads the same folder, read only: `catalog.json` and the Parquet tables. It writes nothing and keeps nothing (no
  database, no sessions; a secret key of its own at each start).
- **A dataset published there is live within a minute**, without touching the container (the portal rereads
  `catalog.json`). New code is a new image. A dataset's release is never changed in place once it is public: its
  files are cached by browsers, so a change is a new version (AGENTS.md).

## Publishing, from G's Mac (only when G says)

**The data.** Build the data root as before (AGENTS.md "Development"): `data/published`. Then
`MODE=dry bash cellportal/deploy/salmobase.sh publish` says what would go, and `MODE=run` sends it:
- to Orion's copy of the datafiles (`/mnt/project/ELIXIR/salmobase/datafiles`), then from an Orion login node to the
  server (`ssh salmobase` there; `SERVER=test.salmobase` for the test server), each file readable by all;
- `catalog.json` last, so the live portal never lists a dataset whose files are still on their way;
- then it checks that `catalog.json` answers on the web, and is this data root's.

Nothing is deleted, so earlier versions of a dataset stay. Finder's `.DS_Store` files are left out. Orion's login
nodes cut a long rsync (after 5 to 9 minutes on 2026-11-30): the script tries again by itself, and rsync goes on from
where it stopped. A cut leaves rsync's temporary files and folders it had not opened up to the web yet: the script
removes the first and sets every folder and file on the server readable by all (755, 644) on each run. The first
publish sent the whole data root (4.3 GB, 38,828 files: about 20 minutes from the Mac to Orion, 3 from Orion to the
server); later ones send only what changed.

**The image.** Tag the code, from main, with the portal's version in `cellportal/pyproject.toml`:
`git tag v<version> && git push origin v<version>`. The release workflow builds the image for the server
(linux/amd64), checks that it starts and serves its pages, and attaches it to the tag's GitHub Release with
`compose.salmobase.yml` and `salmobase.sh`. To try a commit without a tag, `REF=<commit> bash
cellportal/deploy/salmobase.sh image <version>` builds the same file into `data/docker/` (Docker on the Mac; about a
minute).

The Mac reaches Orion, and Orion reaches the server (checked 2026-11-30: web-05, x86_64, Docker 29, 1.2 TB free under
the datafiles, which are a link to `/data/datafiles`; G's account there is in the docker group; the server reaches
GitHub but has no `gh`).

## Install, once (on the server)

**1. The image onto the server.** In a folder of the portal's own (beside salmo-snp's `~/snp` is tidy), the
Release's four files, `V` being its version:
- while the repository is private: `gh release download v$V --repo garethgillard/salmo-cells` where `gh` has access
  (G's Mac), then copy the files to the server (through Orion: `scp` to Orion, then from there to `salmobase`);
- once it is public, as salmo-snp's is, on the server itself:
  `for f in salmo-cells-$V.docker.tar.gz{,.sha256} compose.salmobase.yml salmobase.sh; do curl -fLO https://github.com/garethgillard/salmo-cells/releases/download/v$V/$f; done`.

**2. The container.** `D` is the datafiles folder that salmobase's `app` container mounts at `/datafiles` (the
survey says which).

```bash
cd ~/cells && D=<the datafiles folder>; V=<the version, e.g. 0.6.3>
sha256sum -c "salmo-cells-$V.docker.tar.gz.sha256" && gunzip -c "salmo-cells-$V.docker.tar.gz" | docker load
cp compose.salmobase.yml docker-compose.yml
cat > .env <<EOF
SALMO_CELLS_VERSION=$V
SALMOBASE_NETWORK=<salmobase's network, from the survey: usually <its folder's name>_default>
DATAFILES=$D
SITE=test.salmobase.org
EOF
docker compose up -d && docker compose ps
```

- `SITE` is the name the site answers to: `salmobase.org` on the live server.
- The container listens on the server's own 127.0.0.1:8091 too (`PORTAL_PORT` in `.env` for another port).
- It may use 2 GB and two cores at the most (in `compose.salmobase.yml`). It used about 170 MB after a round of gene
  pages.
- `docker compose ps` says `healthy` once its health page answers: the data root has datasets and genes.

**3. Check it before salmobase knows it:**

```bash
curl -s -H "Host: test.salmobase.org" http://127.0.0.1:8091/cells/health/   # ok: 10 dataset versions, genes salmon-2026-11-17
```

`no data` means `DATAFILES` is not the folder the data root was published in.

**4. The block in salmobase's Apache file.** Add it to `server_config/apache2/salmobase.conf` in salmobase's repository
(https://gitlab.com/elixir-nmbu/salmobase), inside its `<VirtualHost>`. Put it after the `<Location /docs>` block (and
after salmo-snp's `<Location /snp>`, if that is there) and before `ProxyPass /datafiles !`:

```apache
	# salmo-cells, the single-cell portal (https://github.com/garethgillard/salmo-cells): a container of its own, on
	# this network under the name `cells`. Its pages and static files are under /cells/; its data is the datafiles
	# folder's datasets/salmo-cells/data/, served as the other datafiles. disablereuse: the name is looked up for each
	# request, so a new container of the portal is found without a restart here. The portal's answers do not carry
	# the JBrowse CORS headers set above. While no such container runs, /cells answers an error and nothing else changes.
	<Location /cells>
		ProxyPass http://cells:8000/cells timeout=120 disablereuse=On
		ProxyPassReverse http://cells:8000/cells
		RequestHeader set X-Forwarded-Proto "https"
		Header onsuccess unset Access-Control-Allow-Origin
		Header onsuccess unset Access-Control-Allow-Headers
		Header onsuccess unset Access-Control-Expose-Headers
	</Location>
```

It follows the file's own `/docs` block and salmo-snp's. It takes effect when salmobase's `app` image is built again
and its container replaced, so it goes in as a merge request to salmobase's repository, which G accepts. One merge
request can carry both portals' blocks. salmo-snp's brief also says how to try a block on the test server first,
without building anything (`docker cp` into the running container, then `apachectl graceful`). Apache starts with the
block also while no `cells` container runs, so the block and the portal can arrive in either order.

**5. Check it through salmobase**, on the server through its port 80, then from anywhere:

```bash
bash salmobase.sh check http://127.0.0.1 test.salmobase.org
bash salmobase.sh check https://test.salmobase.org
```

It reads the health page, the home page, a dataset's explorer, a static file, and that dataset's `cells.zarr` where
the browser fetches it, and ends with `check: ok` or says what failed. Then open a dataset's explorer in a browser.

Start on the test server; the live one when G says. If the test server has datafiles of its own, publish the data there
first (`SERVER=test.salmobase`).

## Update to a new version (only when G says)

Tag it (above), bring the new Release's files into `~/cells` on the server (step 1), then:

```bash
cd ~/cells && V=<the new version>
sha256sum -c "salmo-cells-$V.docker.tar.gz.sha256" && gunzip -c "salmo-cells-$V.docker.tar.gz" | docker load
cp compose.salmobase.yml docker-compose.yml
sed -i "s/^SALMO_CELLS_VERSION=.*/SALMO_CELLS_VERSION=$V/" .env
docker compose up -d && bash salmobase.sh check http://127.0.0.1 salmobase.org
```

- **New data alone needs none of this**: it is live once published.
- **To go back**: set `SALMO_CELLS_VERSION` in `.env` to the version before (its image is still loaded), then
  `docker compose up -d`.
- **To take the portal away**: `docker compose down` in its folder, the block out of salmobase's Apache file, and the
  folder removed. The data stays in the datafiles until it is deleted there.

## What was tried (2026-11-30)

**Published**: v0.6.3's image as a GitHub Release, and the data root (genes salmon-2026-11-17, atlas 0.1 to 0.3, ten
dataset versions) in salmobase's datafiles at https://salmobase.org/datafiles/datasets/salmo-cells/data/. On the server
all 14 releases match their own `SHA256SUMS`, and a local portal pointed at that address
(`CELLPORTAL_DATA_URL=https://salmobase.org/datafiles/datasets/salmo-cells/data/`) drew the sections from it: salmobase
lets other sites fetch its datafiles (`Access-Control-Allow-Origin: *`).

**On G's Mac, a stand-in of the server**:
- salmobase's own Apache file (its repository's master) with the block, in the official httpd 2.4.71 image;
- the data root mounted where the datafiles would have it;
- the portal started from `compose.salmobase.yml` on the same network, from the image the release workflow builds
  (linux/amd64, run under emulation) and from a native build (`PLATFORM=linux/arm64`).

What worked there:
- the pages, the static files and the data: the explorer drew the tissue sections and the gill's UMAP from
  `/datafiles/datasets/salmo-cells/data/`;
- the downloads (byte ranges), the thumbnails and the project's banner;
- `salmobase.sh check`;
- `/cells` redirects to `/cells/`, and `/cellsfoo` stays salmobase's;
- the portal's answers carry no CORS headers, and the data's keep salmobase's;
- a gene page took about a second, with the container at about 170 MB, in the native build (the x86_64 image took
  ten times longer under emulation on the Mac; on the server it runs natively);
- the image also runs as a local install, the portal serving a data root itself (the Dockerfile says how).

## Not known yet

- From salmo-snp's survey: salmobase's network name, the datafiles folder the `app` container mounts, and whether the
  test and live servers serve the same one.
- Who replaces salmobase's `app` container for the Apache block, and which of salmobase's branches each server runs.
- For G:
  - the Release is private while the repository is, so the server needs the image brought to it (or a token that
    may read the repository), until the repository is public;
  - salmobase's Apache lists the datafiles' folders (`Options Indexes`), so the data root can be browsed as the other
    datafiles can;
  - the NREC demo stays as it is until the portal is live on salmobase.
