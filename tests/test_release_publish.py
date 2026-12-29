"""Releaseflyten: at tagg, ZIP og attestasjon er samme artefakt, og at et
avbrutt forsøk kan kjøres om igjen uten å etterlate en halv release.

Oppsettet er med vilje ikke en mock-karusell. `gh` byttes ut med
`tests/falsk_gh.py`, en liten GitHub-etterligning som *husker* tilstand mellom
kall, så et avbrudd kan etterlate nøyaktig den halvferdige tilstanden neste
kjøring må rydde opp i. `git` er derimot ekte, og kjører mot et ferskt repo i
tmp_path: det er selve git-objektene ZIP-en bygges fra, og en stub av dem ville
bevist at stubben er deterministisk, ikke at bygget er det.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import release_notes  # noqa: E402
import release_publish  # noqa: E402

REPONAVN = "eier/hacs-effektvakt"
VERSJON = "9.9.9"
TAG = f"v{VERSJON}"

CHANGELOG = f"""# Endringer

## [{VERSJON}] - 2026-09-22

### Fikset

- <!--kort--> En ting, med [en lenke](docs/noe.md)
- En detalj som bare hører hjemme i hele loggen
"""

# Den samme seksjonen før datoen er skrevet inn, altså slik den står gjennom
# hele utviklingen mot en versjon.
CHANGELOG_UDATERT = CHANGELOG.replace(f"## [{VERSJON}] - 2026-09-22", f"## [{VERSJON}] - Ikke sluppet")

KOMPONENT = "custom_components/effektvakt"


# --------------------------------------------------------------------------
# Fixturer
# --------------------------------------------------------------------------


def _git(rot: Path, *argv: str) -> str:
    miljo = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
        "GIT_CONFIG_GLOBAL": str(rot / ".gitconfig-tom"),
        "GIT_CONFIG_SYSTEM": str(rot / ".gitconfig-tom"),
    }
    res = subprocess.run(["git", "-C", str(rot), *argv], capture_output=True, text=True, check=True, env=miljo)
    return res.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Et ekte lite git-repo med komponent, CHANGELOG og den lenkede filen."""
    rot = tmp_path / "repo"
    (rot / KOMPONENT / "translations").mkdir(parents=True)
    (rot / KOMPONENT / "www").mkdir()
    (rot / KOMPONENT / "brand").mkdir()
    (rot / "docs").mkdir()
    (rot / KOMPONENT / "manifest.json").write_text(json.dumps({"domain": "effektvakt", "version": VERSJON}) + "\n")
    (rot / KOMPONENT / "__init__.py").write_text("# integrasjonen\n")
    (rot / KOMPONENT / "sensor.py").write_text("SENSOR = 1\n")
    (rot / KOMPONENT / "translations" / "nb.json").write_text('{"title": "Effektvakt"}\n')
    # Kortet og ikonene er ikke pynt i denne pakken: mangler de, får brukeren
    # en integrasjon uten kort. Se KREVDE_FILER i release_publish.
    (rot / KOMPONENT / "www" / "effektvakt-card.js").write_text("customElements.define('effektvakt-card', X);\n")
    (rot / KOMPONENT / "brand" / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n24\n")
    (rot / KOMPONENT / "brand" / "icon@2x.png").write_bytes(b"\x89PNG\r\n\x1a\n48\n")
    (rot / "docs" / "noe.md").write_text("# Noe\n")
    (rot / "CHANGELOG.md").write_text(CHANGELOG)
    (rot / "README.md").write_text("ikke med i zipen\n")
    _git(rot, "init", "-q", "-b", "main")
    _git(rot, "add", "-A")
    _git(rot, "commit", "-q", "-m", "alt")
    return rot


@pytest.fixture
def sha(repo: Path) -> str:
    return _git(repo, "rev-parse", "HEAD")


class FalskGitHub:
    """Tilstanden den falske GitHub-en holder, sett fra testen."""

    def __init__(self, sti: Path) -> None:
        self.sti = sti

    def les(self) -> dict:
        return json.loads(self.sti.read_text())

    def skriv(self, tilstand: dict) -> None:
        self.sti.write_text(json.dumps(tilstand, indent=1))

    @property
    def releaser(self) -> list[dict]:
        return self.les()["releaser"]

    def release(self, tag: str = TAG) -> dict | None:
        return next((r for r in self.releaser if r["tag_name"] == tag), None)

    def asset_innhold(self, tag: str = TAG) -> bytes:
        release = self.release(tag)
        assert release is not None
        asset = next(a for a in release["assets"] if a["name"] == release_publish.ASSET_NAVN)
        return bytes.fromhex(self.les()["assets"][asset["id"]])

    def tagg(self, tag: str = TAG) -> dict | None:
        return self.les()["tags"].get(tag)

    def sett_tagg(self, tag: str, sha: str) -> None:
        tilstand = self.les()
        tilstand["tags"][tag] = {"type": "commit", "sha": sha}
        self.skriv(tilstand)

    def attester(self, digest: str, sha: str, workflow: str | None = None) -> None:
        tilstand = self.les()
        tilstand["attestasjoner"].append(
            {
                "digest": digest,
                "sha": sha,
                "repo": REPONAVN,
                "workflow": workflow or f"{REPONAVN}/{release_publish.SIGNER_WORKFLOW}",
            }
        )
        self.skriv(tilstand)

    def kall(self, monster: str) -> list[str]:
        return [k for k in self.les()["kall"] if re.search(monster, k)]


@pytest.fixture
def github(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FalskGitHub:
    """Legg en `gh` på PATH som snakker med en tilstandsfil vi kan se inn i."""
    tilstand = tmp_path / "github.json"
    tilstand.write_text(
        json.dumps(
            {
                "repo": REPONAVN,
                "tags": {},
                "annoterte": {},
                "releaser": [],
                "assets": {},
                "attestasjoner": [],
                "neste_id": 100,
                "kall": [],
            }
        )
    )
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    skall = bin_ / "gh"
    skall.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{REPO / "tests" / "falsk_gh.py"}" "$@"\n')
    skall.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("GH_TILSTAND", str(tilstand))
    # Hovedgren-vakten spør GitHub om commiten er på main. Etterligningen regner
    # det ut med ekte git, mot dette repoet.
    monkeypatch.setenv("GH_REPO_ROOT", str(repo))
    monkeypatch.delenv("GH_FEIL", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    return FalskGitHub(tilstand)


def kjor(repo: Path, *argv: str) -> int:
    return release_publish.main(["--repo-root", str(repo), *argv])


def lag_bunt(
    sti: Path,
    digest: str,
    sha: str,
    *,
    workflow: str | None = None,
    reponavn: str = REPONAVN,
    kjoring: str = "1",
) -> Path:
    """Attestasjonen som fil, i formen falsk_gh.py leser."""
    sti.write_text(
        json.dumps(
            {
                "digest": digest,
                "sha": sha,
                "repo": reponavn,
                "workflow": workflow or f"{REPONAVN}/{release_publish.SIGNER_WORKFLOW}",
                "kjoring": kjoring,
            }
        )
        + "\n"
    )
    return sti


def standard_bunt(repo: Path, sha: str) -> Path:
    digest = bygg(repo, sha, repo.parent / "bunt-grunnlag.zip")
    return lag_bunt(repo.parent / "standard-attestation.json", digest, sha)


def publiser(repo: Path, sha: str, *ekstra: str) -> int:
    bunt = ("--bunt", str(standard_bunt(repo, sha)))
    return kjor(repo, "publish", "--sha", sha, "--repo", REPONAVN, *bunt, *ekstra)


def bygg(repo: Path, sha: str, mal: Path) -> str:
    return release_publish.bygg_zip(release_publish.Git(repo), sha, mal)


@pytest.fixture
def attestert(repo: Path, sha: str, github: FalskGitHub, tmp_path: Path) -> str:
    """Digesten for kandidaten, med en gyldig attestasjon registrert."""
    digest = bygg(repo, sha, tmp_path / "forhaand.zip")
    github.attester(digest, sha)
    return digest


# --------------------------------------------------------------------------
# Deterministisk bygg
# --------------------------------------------------------------------------


def test_to_uavhengige_bygg_gir_byte_lik_zip(repo: Path, sha: str, tmp_path: Path) -> None:
    """Uten dette er «samme artefakt» en påstand ingen kan etterprøve."""
    forste = tmp_path / "en" / "effektvakt.zip"
    andre = tmp_path / "to" / "effektvakt.zip"
    assert bygg(repo, sha, forste) == bygg(repo, sha, andre)
    assert forste.read_bytes() == andre.read_bytes()


def test_bygget_tar_bare_sporede_komponentfiler(repo: Path, sha: str, tmp_path: Path) -> None:
    """Usporet søppel i arbeidstreet skal ikke kunne bli med ut til brukerne."""
    (repo / KOMPONENT / "hemmelig.txt").write_text("usporet\n")
    (repo / KOMPONENT / "__pycache__").mkdir()
    (repo / KOMPONENT / "__pycache__" / "x.pyc").write_bytes(b"\x00")

    mal = tmp_path / "effektvakt.zip"
    bygg(repo, sha, mal)
    with zipfile.ZipFile(mal) as zipfil:
        navn = sorted(zipfil.namelist())
        tider = {info.date_time for info in zipfil.infolist()}
        rettigheter = {info.external_attr >> 16 for info in zipfil.infolist()}

    assert navn == [
        "__init__.py",
        "brand/icon.png",
        "brand/icon@2x.png",
        "manifest.json",
        "sensor.py",
        "translations/nb.json",
        "www/effektvakt-card.js",
    ]
    assert "README.md" not in navn, "ZIP-en skal pakkes flatt fra komponentkatalogen"
    assert tider == {release_publish.ZIP_TID[:6]}
    assert rettigheter == {0o644}


def test_bygget_folger_sha_en_og_ikke_arbeidstreet(repo: Path, sha: str, tmp_path: Path) -> None:
    """Endringer som ikke er committet, hører ikke til kandidaten."""
    fasit = bygg(repo, sha, tmp_path / "fasit.zip")
    (repo / KOMPONENT / "sensor.py").write_text("SENSOR = 'endret uten commit'\n")
    assert bygg(repo, sha, tmp_path / "etterpaa.zip") == fasit


# --------------------------------------------------------------------------
# Kortet og ikonene i pakken
#
# HACS pakker ZIP-en rett ut i custom_components/effektvakt/, og det er den
# filen brukeren får, ikke repoet. Ingen test som kjører mot arbeidstreet kan
# se at kortet mangler der, for arbeidstreet har det.
# --------------------------------------------------------------------------


def test_zipen_har_kortet_og_ikonene(repo: Path, sha: str, tmp_path: Path) -> None:
    mal = tmp_path / "effektvakt.zip"
    bygg(repo, sha, mal)
    with zipfile.ZipFile(mal) as zipfil:
        navn = set(zipfil.namelist())
        kort = zipfil.read("www/effektvakt-card.js")

    assert set(release_publish.KREVDE_FILER) <= navn
    assert b"customElements.define" in kort, "kortet skal være hele filen, ikke en tom plassholder"


@pytest.mark.parametrize("krevd", release_publish.KREVDE_FILER)
def test_bygget_stopper_naar_en_krevd_fil_mangler(repo: Path, tmp_path: Path, krevd: str) -> None:
    """En pakke uten kortet gir «Konfigurasjonsfeil» hos brukeren, uten spor.

    Feilen er usynlig i alt annet: integrasjonen laster, sensorene regner
    riktig, og dashbordet sier bare at kortet ikke finnes.
    """
    _git(repo, "rm", "-q", f"{KOMPONENT}/{krevd}")
    _git(repo, "commit", "-q", "-m", f"uten {krevd}")
    uten = _git(repo, "rev-parse", "HEAD")

    with pytest.raises(release_publish.Feil) as feil:
        bygg(repo, uten, tmp_path / "effektvakt.zip")
    assert krevd in str(feil.value)


def test_ekte_repo_pakkes_med_kort_og_ikoner_og_er_bit_likt(tmp_path: Path) -> None:
    """Det samme kravet mot dette repoet, ikke bare mot en fixtur.

    Fixturen over beviser at vakten virker. Denne beviser at den er grønn her:
    flyttes kortet eller ikonene, feller bygget av effektvakt selv.
    """
    forste = bygg(REPO, "HEAD", tmp_path / "en" / "effektvakt.zip")
    andre = bygg(REPO, "HEAD", tmp_path / "to" / "effektvakt.zip")

    assert forste == andre
    assert (tmp_path / "en" / "effektvakt.zip").read_bytes() == (tmp_path / "to" / "effektvakt.zip").read_bytes()

    with zipfile.ZipFile(tmp_path / "en" / "effektvakt.zip") as zipfil:
        navn = set(zipfil.namelist())
    assert set(release_publish.KREVDE_FILER) <= navn
    assert "manifest.json" in navn


# --------------------------------------------------------------------------
# Datoen i CHANGELOG er signalet om at versjonen skal ut
# --------------------------------------------------------------------------


def test_udatert_seksjon_slipper_ingenting(repo: Path, sha: str, github: FalskGitHub) -> None:
    """Manifestet bumpes når arbeidet begynner, så det kan ikke være signalet.

    Uten denne vakten ville første push etter en versjonsbump sluppet en
    halvferdig versjon av seg selv.
    """
    (repo / "CHANGELOG.md").write_text(CHANGELOG_UDATERT)
    _git(repo, "commit", "-q", "-am", "udatert seksjon")
    udatert = _git(repo, "rev-parse", "HEAD")

    assert publiser(repo, udatert) == release_publish.EXIT_OK
    assert github.tagg() is None, "ingen tagg skal opprettes for en versjon som ikke er klar"
    assert github.releaser == []
    assert github.kall("POST") == []


def test_udatert_seksjon_melder_venter(
    repo: Path, sha: str, github: FalskGitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Workflowen gater byggesteget på utfallet, ikke på loggteksten."""
    (repo / "CHANGELOG.md").write_text(CHANGELOG_UDATERT)
    _git(repo, "commit", "-q", "-am", "udatert seksjon")
    udatert = _git(repo, "rev-parse", "HEAD")

    ut = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(ut))
    assert kjor(repo, "plan", "--sha", udatert, "--repo", REPONAVN) == release_publish.EXIT_OK
    assert "utfall=venter" in ut.read_text()

    workflow = (REPO / ".github" / "workflows" / "release.yml").read_text()
    assert workflow.count("steps.plan.outputs.utfall == 'klar'") == 3, (
        "bygg, attestering og publisering skal alle være gatet på at kandidaten er klar"
    )


def test_datert_seksjon_er_det_som_gjor_kandidaten_klar(
    repo: Path, sha: str, github: FalskGitHub, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ut = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(ut))
    assert kjor(repo, "plan", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_OK
    assert "utfall=klar" in ut.read_text()


def test_changelog_i_repoet_er_datert_eller_under_arbeid() -> None:
    """Seksjonen for manifestversjonen finnes, og sier hva den er.

    Enten har den en dato, og da er den klar til å slippes, eller så sier den
    «Ikke sluppet». Det som ikke er lov, er en overskrift som verken er det ene
    eller det andre, for da stopper flyten på et dårlig tidspunkt.
    """
    versjon = json.loads((REPO / KOMPONENT / "manifest.json").read_text())["version"]
    changelog = (REPO / "CHANGELOG.md").read_text()
    overskrift = release_notes._overskrift(changelog, versjon)
    assert overskrift is not None, f"CHANGELOG.md har ingen seksjon for {versjon}"
    dato = (overskrift.group("dato") or "").strip()
    assert release_notes.UTGIVELSESDATO.match(dato) or dato == "Ikke sluppet", (
        f"overskriften for {versjon} sier {dato!r}. Skriv en ISO-dato eller «Ikke sluppet»."
    )


# --------------------------------------------------------------------------
# Fersk publisering
# --------------------------------------------------------------------------


def test_fersk_publisering_binder_tagg_zip_og_attestasjon(
    repo: Path, sha: str, github: FalskGitHub, attestert: str
) -> None:
    assert publiser(repo, sha) == release_publish.EXIT_OK

    assert github.tagg() == {"type": "commit", "sha": sha}
    release = github.release()
    assert release is not None
    assert release["draft"] is False
    assert release["target_commitish"] == sha
    assert hashlib.sha256(github.asset_innhold()).hexdigest() == attestert
    assert sha[:12] not in release["body"], "HACS-noten skal handle om brukerens funksjoner"
    assert attestert not in release["body"], "ZIP-beviset skal ikke fylle brukerteksten"
    assert "Alle commits" not in release["body"]
    assert "## Verifisering" not in release["body"]
    assert "En ting" in release["body"], "CHANGELOG-seksjonen skal være body-en"
    assert "<!--kort-->" not in release["body"], "merket skal ikke bli med ut"
    assert "En detalj" not in release["body"], "body-en er den korte noten, ikke hele seksjonen"


def test_uten_attestasjon_blir_ingenting_publisert(repo: Path, sha: str, github: FalskGitHub) -> None:
    """Ingen attestasjon, ingen release. Og ingen draft eller tagg å rydde."""
    assert publiser(repo, sha) == release_publish.EXIT_STOPP
    assert github.releaser == []
    assert github.tagg() is None


def test_attestasjon_pa_en_annen_commit_stopper(repo: Path, sha: str, github: FalskGitHub, tmp_path: Path) -> None:
    """Nøyaktig feilen v1.16.0 har: ZIP-en er bygget fra en annen commit."""
    digest = bygg(repo, sha, tmp_path / "z.zip")
    github.attester(digest, sha="0" * 40)
    assert publiser(repo, sha) == release_publish.EXIT_STOPP
    assert github.releaser == []


def test_attestasjon_fra_feil_workflow_stopper(repo: Path, sha: str, github: FalskGitHub, tmp_path: Path) -> None:
    digest = bygg(repo, sha, tmp_path / "z.zip")
    github.attester(digest, sha, workflow=f"{REPONAVN}/.github/workflows/noe-annet.yml")
    assert publiser(repo, sha) == release_publish.EXIT_STOPP
    assert github.releaser == []


def test_zip_som_ikke_er_bygget_fra_kandidaten_stopper(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, tmp_path: Path
) -> None:
    """`--zip` gir en ferdig fil. Den kontrolleres mot et nytt bygg av SHA-en."""
    fremmed = tmp_path / "fremmed.zip"
    with zipfile.ZipFile(fremmed, "w") as zipfil:
        zipfil.writestr("__init__.py", "noe annet")
    assert publiser(repo, sha, "--zip", str(fremmed)) == release_publish.EXIT_STOPP
    assert github.releaser == []


# --------------------------------------------------------------------------
# Gjenopptak
# --------------------------------------------------------------------------


def test_gjenopptak_etter_avbrutt_opplasting_bytter_ikke_riktig_asset(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Filen kom fram, svaret gjorde ikke. Neste kjøring skal se det, ikke laste opp på nytt."""
    monkeypatch.setenv("GH_FEIL", "upload_etter_lagring,publish")
    assert publiser(repo, sha) != release_publish.EXIT_OK

    halvveis = github.release()
    assert halvveis is not None and halvveis["draft"] is True, "ingen offentlig release etter avbrudd"
    assets = halvveis["assets"]
    assert len(assets) == 2

    monkeypatch.delenv("GH_FEIL")
    opplastinger_for = len(github.kall("uploads.github.com"))
    assert publiser(repo, sha) == release_publish.EXIT_OK

    ferdig = github.release()
    assert ferdig is not None
    assert ferdig["draft"] is False
    assert ferdig["assets"] == assets, "et korrekt asset ble byttet"
    assert len(github.kall("uploads.github.com")) == opplastinger_for, "lastet opp på nytt unødig"
    assert hashlib.sha256(github.asset_innhold()).hexdigest() == attestert


def test_gjenopptak_etter_feilet_publisering(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_FEIL", "publish")
    assert publiser(repo, sha) == release_publish.EXIT_FEIL
    assert github.release()["draft"] is True

    monkeypatch.delenv("GH_FEIL")
    assert publiser(repo, sha) == release_publish.EXIT_OK
    assert github.release()["draft"] is False
    assert len(github.releaser) == 1, "gjenopptaket lagde en release nummer to"


def test_gjenopptak_gjenbruker_draften_og_skriver_ikke_over_body(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """En draft kan være redigert for hånd. Gjenopptak er ikke en grunn til å kaste det."""
    monkeypatch.setenv("GH_FEIL", "publish")
    publiser(repo, sha)
    tilstand = github.les()
    tilstand["releaser"][0]["body"] = "håndredigert"
    github.skriv(tilstand)

    monkeypatch.delenv("GH_FEIL")
    assert publiser(repo, sha) == release_publish.EXIT_OK
    assert github.release()["body"] == "håndredigert"


def test_korrupt_opplasting_stopper_framfor_a_publisere(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_FEIL", "upload_korrupt")
    assert publiser(repo, sha) == release_publish.EXIT_STOPP
    assert github.release()["draft"] is True, "en korrupt ZIP ble publisert"


def test_asset_med_annen_digest_byttes_ikke_automatisk(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HACS installerer nøyaktig denne filen. Vi vet ikke hva den er, så vi stopper."""
    monkeypatch.setenv("GH_FEIL", "upload_korrupt")
    publiser(repo, sha)
    forrige = github.asset_innhold()

    monkeypatch.delenv("GH_FEIL")
    assert publiser(repo, sha) == release_publish.EXIT_STOPP
    assert github.asset_innhold() == forrige, "det ukjente asset-et ble overskrevet"
    assert github.release()["draft"] is True


# --------------------------------------------------------------------------
# Tagger
# --------------------------------------------------------------------------


def test_tagg_pa_en_annen_sha_stopper_og_flyttes_ikke(
    repo: Path, sha: str, github: FalskGitHub, attestert: str
) -> None:
    github.sett_tagg(TAG, "1" * 40)
    assert publiser(repo, sha) == release_publish.EXIT_STOPP
    assert github.tagg()["sha"] == "1" * 40, "taggen ble flyttet"
    assert github.releaser == []


def test_tagg_fra_forrige_forsok_gjenbrukes(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    """Jobben feilet etter at taggen var dyttet. Den er riktig, og skal stå."""
    github.sett_tagg(TAG, sha)
    assert publiser(repo, sha) == release_publish.EXIT_OK
    assert github.kall("POST repos/.*/git/refs") == [], "forsøkte å opprette en tagg som fantes"


def test_annotert_tagg_derefereres(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    """En annotert tagg peker på et tag-objekt. Uten dereferering ser den feil ut."""
    tilstand = github.les()
    tilstand["tags"][TAG] = {"type": "tag", "sha": "abc123"}
    tilstand["annoterte"]["abc123"] = sha
    github.skriv(tilstand)
    assert publiser(repo, sha) == release_publish.EXIT_OK


# --------------------------------------------------------------------------
# Allerede publisert
# --------------------------------------------------------------------------


def test_publisert_versjon_er_en_verifisert_noop(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert publiser(repo, sha) == release_publish.EXIT_OK
    capsys.readouterr()

    # Main flytter seg videre med uendret manifestversjon. Ny commit, samme versjon.
    (repo / "README.md").write_text("noe nytt\n")
    _git(repo, "commit", "-qam", "etterpå")
    ny_sha = _git(repo, "rev-parse", "HEAD")

    assert publiser(repo, ny_sha) == release_publish.EXIT_OK
    ut = capsys.readouterr().out
    assert "Ingenting å gjøre" in ut
    assert "innhold" in ut and "tagg" in ut
    assert len(github.releaser) == 1


def test_publisert_release_uten_zip_stopper(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    """HACS har ingenting å hente. Det skal ikke gå stille forbi."""
    publiser(repo, sha)
    tilstand = github.les()
    tilstand["releaser"][0]["assets"] = []
    github.skriv(tilstand)
    assert publiser(repo, sha) == release_publish.EXIT_STOPP


def test_publisert_zip_med_feil_innhold_stopper(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    publiser(repo, sha)
    tilstand = github.les()
    asset = next(a for a in tilstand["releaser"][0]["assets"] if a["name"] == release_publish.ASSET_NAVN)
    tilstand["assets"][asset["id"]] = _tom_zip().hex()
    github.skriv(tilstand)
    assert publiser(repo, sha) == release_publish.EXIT_STOPP


def _tom_zip() -> bytes:
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zipfil:
        zipfil.writestr("__init__.py", "noe helt annet")
    return buffer.getvalue()


def test_verify_feller_der_plan_bare_advarer(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    """Eldre releaser kan ikke være byte-like. Da skal main ikke gå rød av dem,
    men `verify` skal fortsatt si fra."""
    publiser(repo, sha)
    tilstand = github.les()
    tilstand["attestasjoner"] = []
    github.skriv(tilstand)

    assert kjor(repo, "plan", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_OK
    assert kjor(repo, "verify", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_STOPP


def test_verify_pa_noe_som_ikke_er_sluppet_stopper(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    assert kjor(repo, "verify", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_STOPP


# --------------------------------------------------------------------------
# Tørrkjøring og utfall
# --------------------------------------------------------------------------


def test_torrkjoring_skriver_ingenting(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    assert publiser(repo, sha, "--dry-run") == release_publish.EXIT_OK
    assert github.releaser == []
    assert github.tagg() is None
    assert [k for k in github.les()["kall"] if k.startswith(("POST", "PATCH", "DELETE"))] == []


def test_plan_melder_utfallet_maskinlesbart(
    repo: Path,
    sha: str,
    github: FalskGitHub,
    attestert: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Workflowen skal ikke måtte grep-e norsk prosa for å vite om den skal bygge."""
    utfil = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(utfil))

    assert kjor(repo, "plan", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_OK
    assert "utfall=klar\n" in utfil.read_text()

    publiser(repo, sha)
    utfil.write_text("")
    assert kjor(repo, "plan", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_OK
    assert "utfall=noop\n" in utfil.read_text()


def test_make_latest_settes_eksplisitt(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    """GitHub sin default gjør en gammel patch til «latest». Valget skal være vårt."""
    tilstand = github.les()
    tilstand["releaser"].append({"id": "1", "tag_name": "v99.0.0", "draft": False, "assets": [], "body": ""})
    github.skriv(tilstand)

    assert publiser(repo, sha) == release_publish.EXIT_OK
    assert github.release()["make_latest"] == "false"


# --------------------------------------------------------------------------
# Hovedgrenen
# --------------------------------------------------------------------------


def _sidegren(repo: Path, navn: str = "sidegren", versjon: str = VERSJON) -> str:
    """En commit som aldri har vært på main. Arbeidstreet blir stående der."""
    _git(repo, "checkout", "-qb", navn)
    (repo / KOMPONENT / "sensor.py").write_text("SENSOR = 'fra en gren'\n")
    if versjon != VERSJON:
        (repo / KOMPONENT / "manifest.json").write_text(json.dumps({"domain": "effektvakt", "version": versjon}) + "\n")
        (repo / "CHANGELOG.md").write_text(CHANGELOG.replace(VERSJON, versjon))
    _git(repo, "commit", "-qam", "noe på en gren")
    return _git(repo, "rev-parse", "HEAD")


def test_commit_utenfor_hovedgrenen_slippes_ikke(repo: Path, sha: str, github: FalskGitHub) -> None:
    """workflow_dispatch kan kjøres hvor som helst. Det som går ut, kommer fra main."""
    side = _sidegren(repo)
    digest = bygg(repo, side, repo / "dist" / "gren.zip")
    github.attester(digest, side)

    assert publiser(repo, side) == release_publish.EXIT_STOPP
    assert github.releaser == []
    assert github.tagg() is None


def test_plan_stopper_ogsa_utenfor_hovedgrenen(repo: Path, sha: str, github: FalskGitHub) -> None:
    """Vakten skal felle i første steg, ikke først når noe skal skrives."""
    side = _sidegren(repo)
    assert kjor(repo, "plan", "--sha", side, "--repo", REPONAVN) == release_publish.EXIT_STOPP


def test_eldre_commit_pa_hovedgrenen_er_greit(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    """Gjenopptak på en commit main har passert, er nettopp det vakten skal slippe gjennom."""
    (repo / "README.md").write_text("main har gått videre\n")
    _git(repo, "commit", "-qam", "etterpå")
    assert publiser(repo, sha) == release_publish.EXIT_OK


def test_proveslipp_bare_for_proveversjonen(repo: Path, sha: str, github: FalskGitHub) -> None:
    """Unntaksveien kan ikke slippe en ekte versjon, uansett hvem som huker av."""
    side = _sidegren(repo)
    digest = bygg(repo, side, repo / "dist" / "gren.zip")
    github.attester(digest, side)

    assert publiser(repo, side, "--proveslipp") == release_publish.EXIT_STOPP
    assert github.releaser == []


def test_proveslipp_med_proveversjonen_gar_gjennom(repo: Path, sha: str, github: FalskGitHub) -> None:
    """Prøvekjøringen mot engangstagg trenger en ekte workflow-kjøring for å bli attestert."""
    side = _sidegren(repo, versjon=release_publish.PROVEVERSJON)
    digest = bygg(repo, side, repo / "dist" / "gren.zip")
    github.attester(digest, side)

    assert publiser(repo, side, "--proveslipp") == release_publish.EXIT_OK
    release = github.release(f"v{release_publish.PROVEVERSJON}")
    assert release is not None
    assert release["prerelease"] is True, "en prøvetagg skal ikke se ut som noe å installere"
    assert release["make_latest"] == "false", "en prøvetagg ble latest"


# --------------------------------------------------------------------------
# Draft fra en annen commit
# --------------------------------------------------------------------------


def test_draft_fra_en_annen_commit_gjenbrukes_ikke(
    repo: Path, sha: str, github: FalskGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Taggen ble slettet for hånd, draften ble stående. Body-en beskriver commit A."""
    digest_a = bygg(repo, sha, repo / "dist" / "a.zip")
    github.attester(digest_a, sha)
    monkeypatch.setenv("GH_FEIL", "publish")
    publiser(repo, sha)
    monkeypatch.delenv("GH_FEIL")

    # Mennesket sletter taggen, men lar draften stå.
    tilstand = github.les()
    del tilstand["tags"][TAG]
    github.skriv(tilstand)

    (repo / KOMPONENT / "sensor.py").write_text("SENSOR = 2\n")
    _git(repo, "commit", "-qam", "samme versjon, ny commit")
    ny_sha = _git(repo, "rev-parse", "HEAD")
    github.attester(bygg(repo, ny_sha, repo / "dist" / "b.zip"), ny_sha)

    assert publiser(repo, ny_sha) == release_publish.EXIT_STOPP
    assert github.tagg() is None, "taggen ble opprettet før draften var sjekket"
    assert github.release()["draft"] is True
    assert github.release()["target_commitish"] == sha, "draften hører fortsatt til den gamle commiten"


def test_handskrevet_draft_gjenbrukes_fortsatt(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    """En draft laget i nettleseren peker på en gren, ikke en commit. Den skal ut."""
    tilstand = github.les()
    tilstand["releaser"].append(
        {
            "id": "77",
            "tag_name": TAG,
            "target_commitish": "main",
            "body": "skrevet for hånd",
            "draft": True,
            "assets": [],
        }
    )
    github.skriv(tilstand)

    assert publiser(repo, sha) == release_publish.EXIT_OK
    assert github.release()["draft"] is False
    assert github.release()["body"] == "skrevet for hånd"


# --------------------------------------------------------------------------
# Attestasjonen som fil
# --------------------------------------------------------------------------


def _bunt_asset(github: FalskGitHub) -> dict:
    release = github.release()
    assert release is not None
    (asset,) = [a for a in release["assets"] if a["name"] == release_publish.BUNT_NAVN]
    return asset


def test_attestasjonsfilen_leses_tilbake_for_publisering(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, tmp_path: Path
) -> None:
    bunt = lag_bunt(tmp_path / "attestation.json", attestert, sha)
    assert publiser(repo, sha, "--bunt", str(bunt)) == release_publish.EXIT_OK

    asset = _bunt_asset(github)
    assert bytes.fromhex(github.les()["assets"][asset["id"]]) == bunt.read_bytes()
    kall = github.les()["kall"]
    lastet_opp = next(i for i, k in enumerate(kall) if k.endswith(f"name={release_publish.BUNT_NAVN}"))
    lest = next(i for i, k in enumerate(kall) if k.endswith(f"/releases/assets/{asset['id']}"))
    publisert = next(i for i, k in enumerate(kall) if k.startswith("PATCH "))
    assert lastet_opp < lest < publisert


@pytest.mark.parametrize("feil", ["zip", "commit", "workflow", "repo", "ikke json"])
@pytest.mark.parametrize("ekstra", [(), ("--dry-run",)])
def test_bunt_som_ikke_gjelder_zipen_stopper_for_noe_skrives(
    repo: Path,
    sha: str,
    github: FalskGitHub,
    attestert: str,
    tmp_path: Path,
    feil: str,
    ekstra: tuple[str, ...],
) -> None:
    """GitHub har en gyldig attestasjon. Det er filen som er feil, og den går ut til brukerne."""
    bunt = tmp_path / "attestation.json"
    if feil == "ikke json":
        bunt.write_text("<html>\n")
    else:
        lag_bunt(
            bunt,
            "f" * 64 if feil == "zip" else attestert,
            "0" * 40 if feil == "commit" else sha,
            workflow=f"{REPONAVN}/.github/workflows/noe-annet.yml" if feil == "workflow" else None,
            reponavn="noen/andre" if feil == "repo" else REPONAVN,
        )
    assert publiser(repo, sha, "--bunt", str(bunt), *ekstra) == release_publish.EXIT_STOPP
    assert github.releaser == []
    assert github.tagg() is None


def test_uten_bunt_blir_ingenting_publisert(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, tmp_path: Path
) -> None:
    assert publiser(repo, sha, "--bunt", str(tmp_path / "finnes-ikke.json")) == release_publish.EXIT_STOPP
    assert kjor(repo, "publish", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_STOPP
    assert github.releaser == []
    assert github.tagg() is None


def test_gjenopptak_beholder_gyldig_bunt_fra_forrige_forsok(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """En ny kjøring attesterer på nytt. Filen på draften er en annen, men like gyldig."""
    forste = lag_bunt(tmp_path / "forste.json", attestert, sha, kjoring="1")
    andre = lag_bunt(tmp_path / "andre.json", attestert, sha, kjoring="2")
    monkeypatch.setenv("GH_FEIL", "publish")
    assert publiser(repo, sha, "--bunt", str(forste)) == release_publish.EXIT_FEIL
    asset = _bunt_asset(github)

    monkeypatch.delenv("GH_FEIL")
    assert publiser(repo, sha, "--bunt", str(andre)) == release_publish.EXIT_OK
    assert _bunt_asset(github)["id"] == asset["id"]
    assert bytes.fromhex(github.les()["assets"][asset["id"]]) == forste.read_bytes()


def test_ugyldig_bunt_pa_draften_byttes_ikke_automatisk(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_FEIL", "publish")
    publiser(repo, sha)
    tilstand = github.les()
    asset = _bunt_asset(github)
    tilstand["assets"][asset["id"]] = b"noe annet".hex()
    github.skriv(tilstand)

    monkeypatch.delenv("GH_FEIL")
    assert publiser(repo, sha) == release_publish.EXIT_STOPP
    assert github.release()["draft"] is True
    assert bytes.fromhex(github.les()["assets"][asset["id"]]) == b"noe annet"


def test_bunt_som_endres_under_opplasting_stopper(
    repo: Path, sha: str, github: FalskGitHub, attestert: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_FEIL", "bunt_korrupt")
    assert publiser(repo, sha) == release_publish.EXIT_STOPP
    assert github.release()["draft"] is True


@pytest.mark.parametrize("feil", ["mangler", "ugyldig"])
def test_verify_feller_publisert_release_uten_gyldig_bunt(
    repo: Path, github: FalskGitHub, tmp_path: Path, feil: str
) -> None:
    """En låst release kan ikke rettes, så main går ikke rød. `verify` sier fra."""
    (repo / "scripts").mkdir()
    (repo / "scripts" / "release_publish.py").write_text("BUNT_NAVN = 'x'\n")
    _git(repo, "add", "scripts")
    _git(repo, "commit", "-qm", "flyten legger ved bunten")
    sha = _git(repo, "rev-parse", "HEAD")
    github.attester(bygg(repo, sha, tmp_path / "attest.zip"), sha)
    assert publiser(repo, sha) == release_publish.EXIT_OK
    assert kjor(repo, "verify", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_OK

    tilstand = github.les()
    asset = _bunt_asset(github)
    if feil == "mangler":
        release = tilstand["releaser"][0]
        release["assets"] = [a for a in release["assets"] if a["id"] != asset["id"]]
    else:
        tilstand["assets"][asset["id"]] = b"noe annet".hex()
    github.skriv(tilstand)
    assert kjor(repo, "plan", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_OK
    assert kjor(repo, "verify", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_STOPP


def test_verify_krever_ikke_bunt_av_eldre_releaser(repo: Path, sha: str, github: FalskGitHub, attestert: str) -> None:
    publiser(repo, sha)
    tilstand = github.les()
    release = tilstand["releaser"][0]
    release["assets"] = [a for a in release["assets"] if a["name"] != release_publish.BUNT_NAVN]
    github.skriv(tilstand)
    assert kjor(repo, "verify", "--sha", sha, "--repo", REPONAVN) == release_publish.EXIT_OK


def test_workflowen_gir_bunten_fra_attesteringen_videre() -> None:
    steg = yaml.safe_load((REPO / ".github" / "workflows" / "release.yml").read_text())["jobs"]["release"]["steps"]
    attester = next(s for s in steg if "attest-build-provenance@" in s.get("uses", ""))
    publiseringen = next(s for s in steg if s.get("name") == "Verifiser og publiser")
    assert publiseringen["env"]["BUNT"] == f"${{{{ steps.{attester['id']}.outputs.bundle-path }}}}"
    assert '--bunt "$BUNT"' in publiseringen["run"]


def test_hacs_velger_zipen_og_ikke_attestasjonsfilen() -> None:
    """HACS laster ned filen med nøyaktig dette navnet, uansett hva annet som ligger der."""
    hacs = json.loads((REPO / "hacs.json").read_text())
    assert hacs["filename"] == release_publish.ASSET_NAVN
    assert hacs["filename"] != release_publish.BUNT_NAVN
    assert not release_publish.BUNT_NAVN.endswith(".zip")


# --------------------------------------------------------------------------
# Workflow og justfile
# --------------------------------------------------------------------------


def test_release_workflow_venter_pa_hele_ci_grafen() -> None:
    """Hvert testlag må tilhøre kandidatens egen graf, ikke en kjøring ved siden av."""
    ci = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())
    release = yaml.safe_load((REPO / ".github" / "workflows" / "release.yml").read_text())

    required = set(ci["jobs"]) - {"release-gate"}
    assert {"test-unit", "check", "test-ha", "coverage", "hacs", "hassfest"} <= required
    gate = ci["jobs"]["release-gate"]
    assert set(gate["needs"]) == required
    assert gate["if"] == "always()"
    assert not gate.get("continue-on-error", False)
    assert all(not ci["jobs"][job].get("continue-on-error", False) for job in required)
    # PyYAML leser den nakne nøkkelen `on` som True.
    assert "workflow_call" in ci[True], "ci.yml kan ikke kalles av release.yml"

    assert release["jobs"]["ci"]["uses"] == "./.github/workflows/ci.yml"
    assert release["jobs"]["release"]["needs"] == ["ci"]
    assert "workflow_run" not in release[True], "workflow_run gir ikke releasen kontroll over hvilken commit som testes"
    assert release["concurrency"]["cancel-in-progress"] is False
    assert release["permissions"] == {}, "toppnivået skal ikke dele ut rettigheter til alle jobbene"
    assert "push" not in ci[True], (
        "ci.yml kjører fortsatt på push. Da finnes det to kjøringer for en commit på main, "
        "og release.yml venter bare på sin egen."
    )
    assert ci[True]["pull_request"]["branches"] == ["main"]


@pytest.mark.parametrize("result", ["success", "failure", "cancelled", "skipped", "missing"])
@pytest.mark.parametrize("job", ["test-unit", "check", "test-ha", "coverage", "hacs", "hassfest"])
def test_releaseporten_stopper_alt_annet_enn_success(job: str, result: str) -> None:
    """Kjør selve portkommandoen med GitHubs resultatformat, inkludert manglende jobb."""
    ci = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())
    gate = ci["jobs"]["release-gate"]
    (step,) = gate["steps"]
    assert step["env"]["JOB_RESULTS"] == "${{ toJSON(needs) }}"
    results = {name: {"result": "success"} for name in gate["needs"]}
    if result == "missing":
        results.pop(job)
    else:
        results[job]["result"] = result
    completed = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        env={**os.environ, "JOB_RESULTS": json.dumps(results)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == (0 if result == "success" else 1), completed.stderr
    assert f"{job}: {result}" in completed.stdout
    assert ("::error::Release stoppet:" in completed.stdout) is (result != "success")


def test_portsjekken_som_regelsettet_krever_kommer_pa_hver_pr() -> None:
    """Regelsettet for main på GitHub krever en sjekk som heter akkurat dette.

    Bytter jobben navn, eller filtreres workflowen bort på en PR, blir sjekken
    aldri rapportert, og da kan ingen PR merges. Endre regelsettet først.
    """
    ci = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())
    assert [jobb for jobb, felt in ci["jobs"].items() if felt.get("name") == "Releaseport"] == ["release-gate"]
    # PyYAML leser den nakne nøkkelen `on` som True.
    assert ci[True]["pull_request"] == {"branches": ["main"]}, "ingen path-filtre eller andre begrensninger"


def test_release_jobben_har_en_ref_vakt() -> None:
    """workflow_dispatch kan kjøres fra hvilken som helst gren. Publiseringen kan ikke."""
    release = yaml.safe_load((REPO / ".github" / "workflows" / "release.yml").read_text())
    vakt = " ".join(release["jobs"]["release"]["if"].split())

    assert "github.ref == 'refs/heads/main'" in vakt
    assert "inputs.proveslipp" in vakt, "unntaksveien for prøvekjøring skal være eksplisitt"
    assert "proveslipp" in release[True]["workflow_dispatch"]["inputs"]

    workflow = (REPO / ".github" / "workflows" / "release.yml").read_text()
    assert "--proveslipp" in workflow, "inputet må nå fram til scriptet, som binder det til 0.0.0"


def test_workflowen_publiserer_til_slutt_og_attesterer_for_opplasting() -> None:
    """Rekkefølgen i filen er halve garantien. Endres den, er den ikke atomisk lenger."""
    steg = yaml.safe_load((REPO / ".github" / "workflows" / "release.yml").read_text())["jobs"]["release"]["steps"]
    navn = [s.get("name", s.get("uses", "")) for s in steg]
    tekst = " ".join(str(s.get("run", "")) + str(s.get("uses", "")) for s in steg)

    assert navn.index("Bygg deterministisk ZIP") < navn.index("Attester bygget")
    assert navn.index("Attester bygget") < navn.index("Verifiser og publiser")
    assert "release_publish.py publish" in tekst
    assert "action-gh-release" not in tekst, "action-gh-release publiserer med én gang og tar ikke target_commitish"


def test_justfile_og_workflow_kaller_samme_kjerne() -> None:
    """Én flyt, ikke en for CI og en for hånd."""
    justfile = (REPO / "justfile").read_text()
    workflow = (REPO / ".github" / "workflows" / "release.yml").read_text()

    i_just = set(re.findall(r"release_publish\.py (\w+)", justfile))
    i_workflow = set(re.findall(r"release_publish\.py (\w+)", workflow))
    assert {"build", "plan", "verify"} <= i_just
    assert i_workflow <= i_just | {"publish"}
    assert "release-plan" in justfile and "release-zip" in justfile

    # Det workflowen bygger og laster opp, er det hacs.json lover at HACS
    # laster ned. Spriker de to, installerer HACS ingenting.
    hacs = json.loads((REPO / "hacs.json").read_text())
    assert hacs["zip_release"] is True
    assert hacs["filename"] == release_publish.ASSET_NAVN
    assert hacs["hide_default_branch"] is True, (
        "uten hide_default_branch tilbyr HACS installasjon fra default branch, og den har ingen ZIP å hente"
    )
    assert f"--output dist/{release_publish.ASSET_NAVN}" in workflow
    assert f"--zip dist/{release_publish.ASSET_NAVN}" in workflow
