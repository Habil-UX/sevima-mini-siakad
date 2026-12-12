from dataclasses import dataclass

from app.models.krs import Matakuliah
from app.services.krs_validators import ConflictValidator, MAX_SKS


@dataclass(frozen=True)
class CandidateCourse:
    matakuliah: Matakuliah
    is_wajib: bool = True


@dataclass(frozen=True)
class RecommendationResult:
    selected: list[Matakuliah]
    total_sks: int
    mandatory_count: int
    skipped_kode_mk: list[str]


def recommend_krs_schedule(
    candidates: list[CandidateCourse], max_sks: int = MAX_SKS
) -> RecommendationResult:
    """
    Bonus Challenge (+10%): CSP Backtracking Solver untuk rekomendasi jadwal KRS optimal.

    Constraint:
    1. Tidak ada jadwal bentrok (menggunakan ConflictValidator._is_overlapping).
    2. Total SKS <= max_sks (maksimal 24).
    3. Prioritas: memaksimalkan jumlah MK wajib (is_wajib=True), lalu total SKS ideal.
    """
    # Urutkan MK wajib lebih dulu, lalu SKS terbesar untuk pruning lebih cepat
    ordered = sorted(
        candidates,
        key=lambda c: (not c.is_wajib, -c.matakuliah.sks, c.matakuliah.kode_mk),
    )

    best_selection: list[CandidateCourse] = []
    best_score: tuple[int, int] = (0, 0)  # (mandatory_count, total_sks)

    def _conflicts_with_any(mk: Matakuliah, chosen: list[CandidateCourse]) -> bool:
        return any(
            ConflictValidator._is_overlapping(mk, item.matakuliah)
            for item in chosen
        )

    def _backtrack(
        index: int,
        chosen: list[CandidateCourse],
        current_sks: int,
        mandatory_count: int,
    ) -> None:
        nonlocal best_selection, best_score

        if (mandatory_count, current_sks) > best_score:
            best_score = (mandatory_count, current_sks)
            best_selection = list(chosen)

        if index >= len(ordered):
            return

        # Upper-bound pruning
        remaining_mandatory = sum(1 for c in ordered[index:] if c.is_wajib)
        remaining_sks = sum(c.matakuliah.sks for c in ordered[index:])
        max_possible_sks = min(max_sks, current_sks + remaining_sks)
        if (mandatory_count + remaining_mandatory, max_possible_sks) <= best_score:
            return

        cand = ordered[index]
        mk = cand.matakuliah

        # Branch 1: Ambil mata kuliah ini jika memenuhi semua constraint
        if (
            current_sks + mk.sks <= max_sks
            and not _conflicts_with_any(mk, chosen)
        ):
            chosen.append(cand)
            _backtrack(
                index + 1,
                chosen,
                current_sks + mk.sks,
                mandatory_count + (1 if cand.is_wajib else 0),
            )
            chosen.pop()

        # Branch 2: Lewati mata kuliah ini
        _backtrack(index + 1, chosen, current_sks, mandatory_count)

    _backtrack(0, [], 0, 0)

    selected_mks = [c.matakuliah for c in best_selection]
    selected_codes = {mk.kode_mk for mk in selected_mks}
    skipped = [
        c.matakuliah.kode_mk
        for c in candidates
        if c.matakuliah.kode_mk not in selected_codes
    ]
    return RecommendationResult(
        selected=selected_mks,
        total_sks=best_score[1],
        mandatory_count=best_score[0],
        skipped_kode_mk=skipped,
    )
