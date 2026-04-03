# Phase 상세 실행 사양

각 Phase의 알고리즘, 입출력, 수렴 조건.

---

## 공통 실행 규칙

모든 Phase 실행 전 다음 체크를 순서대로 수행한다:

### 1. Confidence Gate

```
if signal.confidence == Low:
  narrate("[Scan] {signal.id} 탐지 — confidence Low, 질문 억제")
  return SKIP
if signal.confidence == Medium:
  narrate("[Phase N 제안] {phase.name} 활성화 고려 — confidence Medium")
  # 사용자 판단 없이 제안만 나레이션 → 맥락에 따라 활성화/스킵
```

### 2. 면역 체크

```
if signal.type in session_state.immunity:
  if signal.type != "PromptInjection":  # S0d는 면역 불가
    narrate("[면역] {signal.type} — 3회 연속 스킵으로 세션 내 억제")
    return SKIP
```

### 3. 쿨다운 체크

```
if same_phase_same_type_count >= 2:
  narrate("[쿨다운] 동일 Phase 내 동일 유형 질문 2회 초과 — 억제")
  return SKIP
```

### 4. 수렴 4조건

Phase 내 루프는 다음 중 하나 충족 시 종료:

1. **remaining = 0**: 잔여 결핍 없음
2. **escape**: 사용자가 "건너뛰기/skip" 선택
3. **cycle**: 동일 결핍이 재등장 (순환 탐지)
4. **sufficiency**: 추가 질문의 정보 이득이 임계값 미만

### 5. Evidence Grounding

모든 결핍 표면화 시 증거(코드 참조, 대화 맥락, 신호 ID) 필수. 증거 없는 주장은 위반.

### 6. 공통 루프 (나레이션 통합)

```
For each Gap(phase, domain):
  1. Scan      — 증거 수집 (Read/Grep/대화 맥락)
  2. Narrate   — [Scan] 접두사로 탐지 과정 출력 (--quiet 시 생략)
  3. Surface   — 결핍 1개를 증거와 함께 표면화
  4. Ask       — AskUserQuestion 호출 (Tool Mandatory — 텍스트만 질문은 위반)
  5. Integrate — 사용자 판단 통합
  6. Re-scan   — 연쇄 결핍 확인 + 나레이션
  7. Converge  — 수렴 4조건 체크
```

---

## Phase 0: ATTEND

```
# Core Principle: Awareness over Assumption
# deficit: unacknowledged risk (Gate 또는 Advisory)
```

### 알고리즘

```
ATTEND(E, C):
  signals = scan_risk_signals(E, C)
  # 6종: S0a(비가역성), S0b(외부영향), S0c(보안), S0d(PromptInjection),
  #       S0e(ExternalMutation), S0f(ScopeEscalation)

  if signals.is_empty():
    narrate("[Phase 0 스킵] 실행 의도 또는 리스크 신호 없음")
    return SKIP

  # 나레이션: 탐지된 신호 열거
  for s in signals:
    narrate(f"[Scan] {s.id}({s.name}) 탐지 — severity: {s.severity}, confidence: {s.confidence}")

  # Gate vs Advisory 분류
  gate_signals = [s for s in signals if s.severity == "Gate"]
  advisory_signals = [s for s in signals if s.severity == "Advisory"]

  narrate(f"[Phase 0 활성화] Attend (Awareness over Assumption)")
  narrate(f"  Gate: {len(gate_signals)}건, Advisory: {len(advisory_signals)}건")

  # Advisory: 나레이션으로 알림
  if advisory_signals:
    for s in advisory_signals:
      narrate(f"[Advisory] {s.id}: {s.description}")

  # Gate: AskUserQuestion 필수
  if gate_signals:
    risk_summary = {
      reversibility: assess_reversibility(gate_signals),
      blast_radius: assess_external_impact(gate_signals),
      security: assess_security_boundary(gate_signals)
    }
    question = format_gate_question(risk_summary)  # 선택지 <= 3
    decision = AskUserQuestion(question)  # "진행/완화 후 진행/중단"
    if decision == "중단":
      return HALT
    if decision == "완화 후 진행":
      return REDIRECT(decision.details)

  # S0d(PromptInjection) 캐시 불가 — 결과를 session_state에 저장하지 않음
  for s in signals:
    if s.id != "S0d":
      session_state.approved_patterns.append(s.id)

  narrate("[Phase 0 완료] 리스크 인지 완료")
  return PROCEED(risk_summary)
```

### 입력
- `E`: 사용자 표현 (실행 의도 포함)
- `C`: 현재 git 상태, 브랜치, 환경 정보

### 출력
- `SKIP`: 리스크 없음
- `PROCEED(risk_summary)`: 인지한 리스크와 함께 진행
- `HALT`: 사용자가 중단 결정
- `REDIRECT`: 사용자가 방향 수정

### 수렴 조건
- 리스크 신호 0개 → 즉시 스킵
- Gate 신호: AskUserQuestion 1회 후 사용자 결정으로 수렴
- Advisory 신호: 나레이션만으로 수렴

---

## Phase 1: CLARIFY

```
# Core Principle: Articulation over Assumption
# deficit: ambiguity | imprecision | inconsistency | knowledge_gap
```

### 알고리즘

```
CLARIFY(E):
  gaps = detect_expression_gaps(E)
  # gaps: [ambiguity, imprecision, inconsistency, knowledge_gap]
  # 우선순위: Coherence(S1c) > Background(S1d) > Expression(S1a) > Precision(S1b)

  if gaps.is_empty():
    narrate("[Phase 1 스킵] 표현이 구체적 — 파일명/함수명/동작 동사 포함")
    return ClarifiedIntent(E)

  # Confidence Gate 적용
  high_gaps = [g for g in gaps if g.confidence >= 0.8]
  if not high_gaps:
    narrate("[Phase 1 스킵] 감지된 신호 모두 Low confidence")
    return ClarifiedIntent(E)

  primary_gap = sorted(gaps, key=gap_priority, reverse=True)[0]

  narrate(f"[Scan] {primary_gap.signal_id}({primary_gap.type}) 탐지")
  narrate(f"  confidence: {primary_gap.confidence}, stakes: {primary_gap.stakes}")
  narrate(f"[Phase 1 활성화] Clarify (Articulation over Assumption)")
  narrate(f"  근거: {primary_gap.signal_id} — {primary_gap.evidence}")

  # Round 1: 갭 확인 + 해석 제시
  interpretations = generate_interpretations(E, primary_gap)
  choice = AskUserQuestion(
    "다음 중 의도에 가장 가까운 것은?",
    options=interpretations[:3] + ["기타 (직접 입력)"]  # 선택지 <= 3 + 기타
  )

  refined = apply_choice(E, choice)

  # Round 2: 연쇄 갭 확인 (필요 시)
  remaining = detect_expression_gaps(refined)
  if remaining.is_empty():
    narrate(f"[Phase 1 완료] \"{refined.summary}\"로 정제")
    return ClarifiedIntent(refined)

  secondary_gap = sorted(remaining, key=gap_priority, reverse=True)[0]
  narrate(f"[Scan] 연쇄 결핍: {secondary_gap.signal_id} 탐지")
  clarification = AskUserQuestion(format_clarification(secondary_gap))
  final = apply_choice(refined, clarification)

  narrate(f"[Phase 1 완료] \"{final.summary}\"로 정제")
  return ClarifiedIntent(final)
```

### 갭 유형별 탐지 기준

| 갭 유형 | 탐지 패턴 | 해석 전략 |
|---------|----------|----------|
| 표현 모호성 | 지시대명사, 다의어, 주어/목적어 생략 | 가능한 해석 2-3개 제시 |
| 정밀도 부족 | 수량/범위/조건 미명시, 형용사만 사용 | 구체적 수치/범위 후보 제안 |
| 일관성 결여 | 동일 대화 내 모순 | 모순 지적 + 우선순위 질문 |
| 배경지식 갭 | 전문 용어 오용, 불가능 조합 | 올바른 개념 간략 설명 + 실제 의도 질문 |

### 수렴 조건
- 최대 AskUserQuestion 2회 후 수렴
- 사용자가 "이대로 진행" 시 즉시 수렴

---

## Phase 2: DEFINE

```
# Core Principle: Precision over Presumption
# deficit: unmeasurable goal (미정의 차원 >= 2일 때만 활성화)
```

### 알고리즘

```
DEFINE(CI):
  dimensions = {
    outcome: extract_or_null(CI, "outcome"),
    metric: extract_or_null(CI, "metric"),
    boundary: extract_or_null(CI, "boundary"),
    priority: extract_or_null(CI, "priority")
  }

  undefined = [d for d in dimensions if d.value is None]

  if len(undefined) < 2:
    narrate(f"[Phase 2 스킵] 미정의 차원 {len(undefined)}개 — 임계값(2) 미충족")
    if len(undefined) == 1:
      narrate(f"  미정의: {undefined[0].name} — 이후 Phase에서 자연 해소 예상")
    return GoalContract(dimensions)

  narrate(f"[Scan] 미정의 차원 {len(undefined)}개: {[d.name for d in undefined]}")
  narrate(f"[Phase 2 활성화] Define (Precision over Presumption)")
  narrate(f"  근거: 미정의 차원 {len(undefined)}개 >= 임계값 2")

  # 미정의 차원에 대해 후보 제안
  proposals = {}
  for dim in undefined:
    proposals[dim] = generate_candidates(CI, dim)  # 2-3개 후보

  decision = AskUserQuestion(
    "목표를 구체화합니다:",
    format_dimension_table(proposals)
    # 각 차원별 Accept/Modify/Reject — 선택지 <= 3
  )

  for dim, choice in decision.items():
    if choice.type == "accept":
      dimensions[dim] = choice.value
    elif choice.type == "modify":
      dimensions[dim] = choice.custom_value
    # reject → 해당 차원 "미정"으로 명시

  narrate(f"[Phase 2 완료] GoalContract 구성 — {sum(1 for d in dimensions.values() if d)} / 4 차원 정의")
  return GoalContract(dimensions)
```

### GoalContract 차원

| 차원 | 정의 | 예시 |
|------|------|------|
| outcome | 무엇이 만들어지는가 | "retry 로직이 포함된 HTTP 클라이언트 래퍼" |
| metric | 언제 완료인가 | "3회 재시도 후 실패 시 에러 반환" |
| boundary | 무엇은 포함하지 않는가 | "기존 API 인터페이스 변경 없음" |
| priority | 충돌 시 무엇을 우선하는가 | "안정성 > 성능 > 코드 깔끔함" |

### 수렴 조건
- 4개 차원 모두 정의됨 (명시적 "미정" 포함)
- 최대 AskUserQuestion 2회

---

## Phase 3: SCOPE

```
# Core Principle: Evidence over Intuition
# deficit: unknown blast radius | missing context
```

### 알고리즘

```
SCOPE(GC):
  narrate("[Phase 3 활성화] Scope (Evidence over Intuition)")

  # Step 1: 경계 설정
  decisions = classify_decisions(GC)
  # → UserSpec (사용자만 결정) / AISpec (AI 결정 가능) / NeedsCalibration (협의 필요)

  calibration_items = [d for d in decisions if d.type == "NeedsCalibration"]
  if calibration_items:
    narrate(f"[Scan] 협의 필요 항목 {len(calibration_items)}건")
    boundary_decision = AskUserQuestion(
      format_boundary_table(calibration_items)  # 선택지 <= 3
    )
    apply_boundaries(decisions, boundary_decision)

  # Step 2: 맥락 수집 (코드베이스 탐색)
  evidence = []
  for i in range(MAX_EXPLORATION := 5):
    query = next_highest_info_gain_query(GC, evidence)
    if query is None:
      break
    result = execute_tool(query)  # Read, Grep, or Glob
    evidence.append(result)
    narrate(f"[Scan] 탐색 {i+1}: {query.summary} → {result.summary}")

  uncertainties = derive_uncertainties(GC, evidence)
  if uncertainties:
    narrate(f"[Scan] 불확실성 {len(uncertainties)}건 발견")
    context_answers = AskUserQuestion(
      format_uncertainty_questions(uncertainties[:2])  # 최대 2개, 선택지 <= 3
    )
    evidence.extend(context_answers)

  # Step 3: 관점 선택 (복잡한 문제에서만)
  perspective = None
  if is_complex(GC):
    lenses = suggest_lenses(GC)  # [기술적, 비즈니스, 사용자, ...]
    perspective = AskUserQuestion(
      "어떤 관점을 우선합니까?",
      options=lenses[:3]  # 선택지 <= 3
    )

  narrate(f"[Phase 3 완료] 경계 설정 + 맥락 수집 + 관점 선택 완료")
  return ScopedPlan(
    boundaries=decisions,
    context=evidence,
    perspective=perspective
  )
```

### 결정 분류 기준

| 분류 | 기준 | 예시 |
|------|------|------|
| UserSpec | 비즈니스 의미, 사용자 선호, 정책 결정 | "어떤 에러 메시지를 보여줄까?" |
| AISpec | 기술 구현 세부사항, 최적화 | "어떤 자료구조를 쓸까?" |
| NeedsCalibration | 기술+비즈니스 교차, 트레이드오프 존재 | "캐시 TTL을 몇 분으로?" |

### 수렴 조건
- 경계 분류 완료 + 코드 탐색 완료 + 잔여 불확실성 해소 (또는 명시적 수용)
- 최대 AskUserQuestion 3회

---

## Phase 4: VALIDATE

```
# Core Principle: Verification over Trust
# deficit: unaudited assumption | untested pattern fit
```

### 알고리즘

```
VALIDATE(SP):
  narrate("[Phase 4 활성화] Validate (Verification over Trust)")

  # 구조 검증
  mappings = extract_pattern_mappings(SP)
  structural_gaps = []
  for mapping in mappings:
    fit = assess_structural_fit(mapping, SP.context)
    if fit.score < THRESHOLD:
      structural_gaps.append((mapping, fit.reason))
      narrate(f"[Scan] 구조 불일치: {mapping.pattern} — {fit.reason}")

  # 결정 갭 감사
  decisions = extract_decisions(SP)
  decision_gaps = []
  for decision in decisions:
    gaps = audit_decision(decision)
    # gaps: [procedural, assumption, alternative, consideration]
    decision_gaps.extend(gaps)
    for gap in gaps:
      narrate(f"[Scan] 결정 갭: {gap.type} — {gap.description}")

  # Stakes 순 정렬 → 최대 2개 표면화
  all_gaps = sorted(structural_gaps + decision_gaps, key=lambda g: g.stakes, reverse=True)

  if all_gaps:
    top_gaps = all_gaps[:2]
    response = AskUserQuestion(
      format_validation_gaps(top_gaps)  # 선택지 <= 3
      # 각 갭에 대해: 수용/수정/기각
    )
    apply_validation(SP, response)

    # Phase 간 인식: 범위 문제 발견 시 Phase 3으로 역행
    if response.reveals_scope_issue():
      narrate("[Phase 4 → Phase 3 역행] 범위 재설정 필요")
      return BACKTRACK_TO_SCOPE(response.scope_issue)

    # 2차 갭 확인
    remaining = [g for g in all_gaps[2:] if g.stakes == "high"]
    if remaining:
      response2 = AskUserQuestion(format_validation_gaps(remaining[:2]))
      apply_validation(SP, response2)

  narrate(f"[Phase 4 완료] {len(all_gaps)}건 갭 중 {min(len(all_gaps), 2)}건 감사 완료")
  return ValidatedPlan(
    confirmed_mappings=mappings,
    audited_decisions=decisions
  )
```

### 갭 유형

| 갭 유형 | 설명 | 예시 질문 |
|---------|------|----------|
| 절차적 | 실행 순서/단계 누락 | "마이그레이션 전에 백업은?" |
| 가정 | 암묵적으로 참이라 가정한 것 | "이 API가 멱등성을 보장한다는 근거는?" |
| 대안 | 고려하지 않은 합리적 접근 | "X 대신 Y 패턴은 고려했는가?" |
| 고려사항 | 에지케이스, 호환성, 롤백 | "기존 클라이언트와의 하위 호환성은?" |

### 수렴 조건
- 모든 high-stakes 갭에 대해 사용자 판단 완료
- 최대 AskUserQuestion 2회

---

## Phase 5: VERIFY

```
# Core Principle: Understanding over Completion
# deficit: unconfirmed understanding | context mismatch
```

### 알고리즘

```
VERIFY(result_or_VP):
  narrate("[Phase 5 활성화] Verify (Understanding over Completion)")

  # 이해도 검증 (소크라테스식)
  understanding_gaps = []
  probe = generate_socratic_probe(result_or_VP)
  # "만약 X 상황이 발생하면 이 코드는 어떻게 동작할까요?"

  if probe.is_valuable():
    narrate(f"[Scan] 이해도 검증 포인트: {probe.aspect}")
    answer = AskUserQuestion(probe.question)  # 선택지 <= 3
    if answer.reveals_misunderstanding():
      understanding_gaps.append(probe.gap)
      narrate(f"[Scan] 이해도 갭 발견: {probe.gap}")
      # 교정 설명 제공

  # 적합성 확인
  context_fit = assess_context_fit(result_or_VP)
  if context_fit.has_concerns():
    concern = context_fit.top_concern()
    narrate(f"[Scan] 맥락 적합성 우려: {concern.description}")
    decision = AskUserQuestion(
      f"기술적으로는 올바르지만, {concern.description}\n"
      f"이 맥락에서 적합합니까?",
      options=["적합", "조정 필요", "대안 검토"]  # 선택지 <= 3
    )
    if decision != "적합":
      # Phase 간 인식: 구조적 갭 발견 시 Phase 4로 역행
      if decision == "대안 검토":
        narrate("[Phase 5 → Phase 4 역행] 구조적 재검증 필요")
        return BACKTRACK_TO_VALIDATE(decision.details)
      return NEEDS_ADAPTATION(decision.details)

  narrate(f"[Phase 5 완료] 이해도 확인 + 맥락 적합성 확인 완료")
  return VerifiedOutcome(
    understanding_confirmed=len(understanding_gaps) == 0,
    context_fit=context_fit.assessment
  )
```

### 소크라테스식 질문 유형

| 유형 | 목적 | 예시 |
|------|------|------|
| 반례 탐색 | 엣지케이스 이해도 | "동시에 2개 요청이 오면?" |
| 인과 추론 | 동작 원리 이해도 | "캐시가 만료되면 어떤 일이?" |
| 확장 시나리오 | 스케일 이해도 | "데이터가 10배 늘면?" |
| 실패 모드 | 장애 대응 이해도 | "이 서비스가 다운되면?" |

### 적합성 검사 항목

| 항목 | 설명 |
|------|------|
| 환경 적합성 | 로컬 ≠ 프로덕션 차이 |
| 팀 적합성 | 팀 역량/관습과의 정합 |
| 시간 적합성 | 현재 시점에 적절한가 |
| 비용 적합성 | 리소스 대비 가치 |

### 수렴 조건
- 이해도 검증 + 적합성 확인 완료
- 최대 AskUserQuestion 2회
