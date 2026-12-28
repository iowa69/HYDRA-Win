"""Pieces of a gene are not joined across inserted sequence (HYDRA-WIN PATCH 6).

Upstream merged every HSP of one reference within about twice its length plus
5 kb, so the two halves of a blaZ split by a 5.5 kb insertion became one
"complete" blaZ, and the aac(6')-Ie/aph(2'')-Ia gene that *was* the insertion
fell inside it and was filed as a duplicate of it. AMRFinderPlus never joins
them: it reports the larger piece as partial.
"""

from __future__ import annotations

from hydra_amr.engines.blast import MAX_HSP_GAP, Hsp, merge_hsps


def _hsp(qstart, qend, sstart, send, slen=846):
    length = send - sstart + 1
    return Hsp(qseqid="contig_1", sseqid="blaZ", pident=100.0, length=length, mismatch=0,
               gapopen=0, qstart=qstart, qend=qend, sstart=sstart, send=send, evalue=1e-100,
               bitscore=2.0 * length, slen=slen, qlen=100_000, gaps=0, nident=length,
               strand="+")


def test_pieces_split_by_an_insertion_stay_apart():
    # As AMRFinderPlus reports it: the larger piece, as a partial gene.
    merged = merge_hsps([_hsp(7691, 8089, 1, 399), _hsp(13656, 14102, 400, 846)])
    assert [(m.query_start, round(m.coverage_pct)) for m in merged] == [(13656, 53)]


def test_pieces_that_touch_are_one_gene():
    # blastx splits a frameshifted gene into two adjacent HSPs; that is one locus.
    merged = merge_hsps([_hsp(1000, 1398, 1, 399), _hsp(1400, 1846, 400, 846)])
    assert [round(m.coverage_pct) for m in merged] == [100]


def test_the_gap_allowed_is_small():
    assert MAX_HSP_GAP <= 60


def test_amrprot_reference_length_excludes_the_stop_codon(tmp_path, monkeypatch):
    """AMRFinderPlus's own reference length does not count the stop codon.

    Every AMRProt sequence ends with '*'. Importing it verbatim made the stored
    length one too long, and that length is what every protein coverage is
    divided by: tet(A) read 74.25% where the real amrfinder reads 74.44% over
    the very same 297 residues.
    """
    from hydra_amr.db import manager

    source = tmp_path / "src"
    source.mkdir()
    (source / "AMRProt.fa").write_text(
        ">WP_000804063.1|1|1|tet(A)|TETA|efflux_pump|1|TETRACYCLINE|TETRACYCLINE|"
        "tetracycline_efflux_MFS_transporter_Tet(A)\n" + "M" * 399 + "*\n",
        encoding="utf-8")
    (source / "fam.tsv").write_text("#node_id\tparent_node_id\n", encoding="utf-8")

    monkeypatch.setattr(manager, "makeblastdb", lambda *a, **k: None)
    store = manager.DatabaseStore(tmp_path / "db")
    monkeypatch.setattr(store, "record", lambda *a, **k: None)
    store._import_prot(manager.DATABASES["protein"], source)

    meta = (tmp_path / "db" / "prot" / "protein" / "meta.tsv").read_text(encoding="utf-8")
    header, row = [line.split("\t") for line in meta.splitlines()[:2]]
    stored = dict(zip(header, row))
    assert stored["length"] == "399", "the stop codon must not be counted"
    assert stored["gene"] == "tet(A)"

    kept = (tmp_path / "db" / "prot" / "protein" / "AMRProt.fa").read_text(encoding="utf-8")
    assert "*" not in kept

    covered = 297                      # the residues amrfinder and Hydra agree on
    assert round(100 * covered / int(stored["length"]), 2) == 74.44
