<?php
/* Độ lợi thông tin (information gain) và cập nhật Bayes – theo MedClarify (2026).
 * IG(q) = H(D) − [P(có)·H(D|có) + P(không)·H(D|không)]
 */

function norm_name(string $s): string {
    $s = mb_strtolower(trim($s), 'UTF-8');
    $s = preg_replace('/\(.*?\)/u', '', $s);
    $s = preg_replace('/[^\p{L}\p{N}\s]/u', ' ', $s);
    return trim(preg_replace('/\s+/u', ' ', $s));
}

function normalize_dist(array $d): array {
    $tot = 0.0;
    foreach ($d as $v) $tot += max((float)$v, 0.0);
    if ($tot <= 0) { $n = max(count($d), 1); return array_map(fn($v) => 1.0 / $n, $d); }
    return array_map(fn($v) => max((float)$v, 0.0) / $tot, $d);
}

function temperature_scale(array $d, float $T = 1.1): array {
    return normalize_dist(array_map(fn($v) => pow($v + 1e-9, 1.0 / $T), $d));
}

function entropy(array $d): float {
    $h = 0.0;
    foreach ($d as $p) if ($p > 0) $h -= $p * log($p, 2);
    return $h;
}

function clip_p($p): float { return min(max((float)$p, 0.02), 0.98); }

function bayes_update(array $prior, array $p_yes, string $answer): array {
    if ($answer !== 'co' && $answer !== 'khong') return $prior;
    $post = [];
    foreach ($prior as $d => $p) {
        $py = clip_p($p_yes[$d] ?? 0.5);
        $post[$d] = $p * ($answer === 'co' ? $py : 1.0 - $py);
    }
    return normalize_dist($post);
}

function info_gain(array $belief, array $p_yes): float {
    if (!$belief) return 0.0;
    $py = 0.0;
    foreach ($belief as $d => $p) $py += $p * clip_p($p_yes[$d] ?? 0.5);
    $pn = 1.0 - $py;
    return entropy($belief) - ($py * entropy(bayes_update($belief, $p_yes, 'co')) + $pn * entropy(bayes_update($belief, $p_yes, 'khong')));
}

function merge_beliefs(array $bayes_post, array $llm_dist, float $alpha = 0.5): array {
    if (!$bayes_post) return normalize_dist($llm_dist);
    $bmap = [];
    foreach ($bayes_post as $k => $v) $bmap[norm_name($k)] = $v;
    $out = [];
    foreach ($llm_dist as $d => $q) $out[$d] = $alpha * ($bmap[norm_name($d)] ?? 0.0) + (1 - $alpha) * $q;
    return normalize_dist($out);
}

function should_stop(array $belief, int $turn, array $c, ?float $best_ig): array {
    $ps = array_values($belief);
    rsort($ps);
    $ps = array_merge($ps, [0.0, 0.0]);
    if ($turn >= $c['max_turns']) return [true, 'max_turns'];
    if ($turn >= 1 && $ps[0] >= $c['p_stop']) return [true, 'confident'];
    if ($turn >= 1 && $ps[0] - $ps[1] >= $c['gap_stop']) return [true, 'gap'];
    if ($best_ig !== null && $turn >= 1 && $best_ig < $c['min_ig']) return [true, 'no_info_gain'];
    return [false, ''];
}

function ranked(array $belief): array { arsort($belief); return $belief; }
