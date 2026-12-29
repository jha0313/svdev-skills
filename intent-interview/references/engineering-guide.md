# 과설계와 근시안 사이의 판단

스펙의 해결책을 고를 때 봐요. 크기가 아니라 이유로 골라요. 지금 목표에 필요하고 더 나은 관행이면 커도 그 길로 가요. 그 이유가 없으면 가장 단순한 안으로 가요.

| # | 질문 | 크게 가요 | 작게 가요 | 출처 |
|---|---|---|---|---|
| 1 | 지금 확인된 필요인가요? | 사용자 목표, 실제 버그, 정해진 요구가 지금 있어요. | 이유가 “나중에 필요할지도”뿐이에요. 만들지 않아요. | [Google 코드 리뷰](https://google.github.io/eng-practices/review/reviewer/looking-for.html), [Google SRE](https://sre.google/sre-book/simplicity/) |
| 2 | 되돌리기 어려운가요? | 데이터 형식, 공개 API, 삭제, 돈, 권한이에요. 먼저 대안을 비교하고 설계해요. | 쉽게 되돌려요. 단순한 안을 바로 만들고 배워요. | [Amazon 2015 주주서한](https://s2.q4cdn.com/299287126/files/doc_financials/annual/2015-Letter-to-Shareholders.PDF) |
| 3 | 얼마나 오래 쓰고, 누가 기대나요? | 오래 쓰고 다른 코드나 사람이 기대요. 계약과 옮기는 길을 만들어요. | 한 번 쓰는 스크립트예요. 그 일만 하게 해요. | [Software Engineering at Google 1장](https://abseil.io/resources/swe-book/html/ch01.html), [Hyrum's Law](https://www.hyrumslaw.com/) |
| 4 | 기능을 더하나요, 바꾸기 쉽게 하나요? | 시험, 리팩터링, 경계 분리가 이번 변경을 쉽게 해요. | 아직 없는 기능을 위한 옵션, 설정, 확장점이에요. | [Fowler, Yagni](https://martinfowler.com/bliki/Yagni.html) |
| 5 | 지금 검증할 수 있나요? | 깨지면 안 되는 동작이에요. 시험이 커져도 같은 변경에 넣어요. | 시험할 실제 사례가 없어요. 사례가 생길 때 만들어요. | [Software Engineering at Google 11장](https://abseil.io/resources/swe-book/html/ch11.html), [Google Small CLs](https://google.github.io/eng-practices/review/developer/small-cls.html) |
| 6 | 추상화의 사용처가 실제로 둘인가요? | 실제 사용처가 둘 이상이에요. 또는 경계가 더 단순해지고 속이 숨어요. | 사용처가 하나예요. 모양이 다르면 중복을 그대로 둬요. | [Metz, The Wrong Abstraction](https://sandimetz.com/blog/2016/1/20/the-wrong-abstraction), [Ousterhout 6.1절](https://web.stanford.edu/~ouster/cgi-bin/aposd2ndEdExtract.pdf) |
| 7 | 복잡도의 효과를 쟀나요? | 단순한 판이 실제로 모자랐어요. 전후 비교에서 결과가 나아졌어요. | 효과를 재지 않았어요. 단순한 판부터 재요. | [Anthropic, Building effective agents](https://www.anthropic.com/engineering/building-effective-agents) |
| 8 | 혼자 작동하는 단계로 나눌 수 있나요? | 목표 설계는 크게 잡아도 돼요. 단계마다 작동하고 시험이 있어요. | 한 번에 다 만드는 큰 변경이에요. 먼저 나눠요. | [Google Small CLs](https://google.github.io/eng-practices/review/developer/small-cls.html) |
| 9 | 미루는 비용을 적었나요? | 미루면 이번 변경이 복잡도를 남겨요. 지금 정리해요. | 미뤄도 싸요. 한계와 다시 볼 계기를 적고 미뤄요. | [Google 코드 리뷰](https://google.github.io/eng-practices/review/reviewer/pushback.html), [Software Engineering at Google 1장](https://abseil.io/resources/swe-book/html/ch01.html) |

6번의 “둘”은 원문에 없는 실무 기준이에요. 이 규칙이 결과를 낫게 하는지는 아직 재지 않았어요. 확인일은 2026-12-21이에요.
