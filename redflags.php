<?php
/* Lớp an toàn: phát hiện dấu hiệu nguy hiểm ("cờ đỏ") bằng luật, ưu tiên hơn LLM */

const RED_FLAGS = [
    ['đau ngực (dữ dội|nhiều|kinh khủng)|đau ngực.{0,30}khó thở|khó thở.{0,30}đau ngực', 'Đau ngực kèm khó thở'],
    ['khó thở (nặng|dữ dội|nhiều)|không thở được|thở không (nổi|ra hơi)|khó thở (cả )?khi (nghỉ|ngồi yên)', 'Khó thở nặng'],
    ['tím tái|môi tím|co lõm ngực|rút lõm', 'Dấu hiệu suy hô hấp'],
    ['ho ra máu', 'Ho ra máu'],
    ['nôn ra máu|ói ra máu', 'Nôn ra máu'],
    ['phân (màu )?đen|đi ngoài phân đen|phân như bã cà phê', 'Phân đen (nghi xuất huyết tiêu hóa)'],
    ['ngất|lịm đi|lơ mơ|li bì|loạng choạng|choáng váng', 'Lơ mơ / ngất / choáng'],
    ['đau bụng (dữ dội|quằn quại|kinh khủng)|bụng (cứng|căng cứng)', 'Đau bụng dữ dội'],
    ['không (trung tiện|xì hơi)', 'Bí trung tiện'],
    ['nôn (liên tục|ra hết)|uống (nước )?vào là nôn', 'Nôn liên tục, nguy cơ mất nước'],
    ['nước tiểu (ít|vàng sẫm)|tiểu ít', 'Dấu hiệu mất nước'],
    ['sốt (cao )?(trên )?(39[.,]?5|40)', 'Sốt rất cao'],
    ['méo miệng|yếu (nửa người|một bên)|nói khó', 'Dấu hiệu thần kinh khu trú'],
];

function red_flags(string $text): array {
    $t = mb_strtolower($text, 'UTF-8');
    $hits = [];
    foreach (RED_FLAGS as [$pat, $label]) {
        if (preg_match('/' . $pat . '/u', $t) && !in_array($label, $hits, true)) $hits[] = $label;
    }
    return $hits;
}
