# Quality report — Checkpoint 5

- Snapshot: `run_20261020T143013Z`
- Input = accepted + rejected: `6,094,047 = 6,074,658 + 19,389` → **PASS**
- Silver rows: `6,074,658`; duplicate business key: `0` → **PASS**
- Null khóa: `{'video_id': 0, 'trending_date': 0, 'country_code': 0, 'views': 0}`
- Unmatched country dimension: `0`
- Gold daily_country grain unique: `122,938 = 122,938` → **PASS**
- Gold daily_channel grain unique: `5,713,713 = 5,713,713` → **PASS**
- Tổng views Silver = Gold: `53,975,658,373,501 = 53,975,658,373,501` → **PASS**

## Quy tắc kiểm tra
- Silver: 1 dòng = 1 `video_id × country_code × trending_date`; đã dedup.
- Gold: tổng `total_views` phải khớp Silver vì mỗi video/day chỉ còn 1 snapshot.
- `views` là snapshot tích lũy; không cộng dồn nhiều snapshot của cùng video trong cùng ngày.
