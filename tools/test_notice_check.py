"""notice_check 시험 — 2026-12-24 수원당수 A-5 실수 두 가지를 잡고, 맞는 원고에는 조용한지 (네트워크 없음)."""
import notice_check as n

KEY = "lh2015122300021238"
R = {"접수 마감": "2027-01-07", "공급세대": "금회 예비입주자 120명 — 46A-s(주거약자) 20·46B 10·55A-s(주거약자) 20·55B-s(주거약자) 20·55D 30·55D-s(주거약자) 20"}
T = n.notice(KEY)
bad = n.check(KEY, "120명 · 접수 1/5~1/7 16시10분까지 · 보증금 8,800만원 / 월 37만4,000원", T, R)
assert len(bad) == 2 and "16:00" in bad[0] and "80" in bad[1], bad
good = "120명 중 80명은 주거약자용 · 접수 1월 5일~7일 16시까지 · 46B 10명 보증금 8,760만원 월 37만2,300원 · 월 37만원대부터 · 총자산 3억4,500만원"
assert n.check(KEY, good, T, R) == [], n.check(KEY, good, T, R)
assert n.check(KEY, good.replace("8,760", "8,670"), T, R), "틀린 금액을 못 잡음"
print("notice_check ok")
