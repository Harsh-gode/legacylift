def run(inputs: list[str]) -> list[str]:
    """ODFEE - overdraft charges and account status (paragraphs 0000-MAIN, 1000-OVERDRAFT-FEE).

    Example of idiomatic LLM-style output used in tests: business names, no paragraph-per-method structure,
    but COBOL field semantics kept through the runtime helpers.
    """
    queue = list(inputs)

    def read() -> str:
        return queue.pop(0) if queue else ""

    balance_t, limit_t, amount_t, fee_t = Num(9, 2, True), Num(7, 2), Num(9, 2), Num(7, 2)
    report_amount = Edited("---,---,--9.99")

    tier = Alnum(1).fit(read())
    balance = balance_t.fit(numval(Alnum(20).fit(read())))
    overdraft_limit = limit_t.fit(numval(Alnum(20).fit(read())))

    if tier not in ("P", "G", "S"):  # line 28: TIER-KNOWN
        return ["STATUS : INVALID TIER"]

    if balance >= 0:  # line 32
        status, fee = "IN CREDIT", fee_t.fit(0)
    else:  # 1000-OVERDRAFT-FEE
        overdrawn = amount_t.fit(-balance)
        if overdrawn > overdraft_limit:  # line 46
            excess = amount_t.fit(overdrawn - overdraft_limit)
            fee = fee_t.fit(500 + excess * D("0.02"), rounded=True)
            status = "OVER LIMIT"
        else:
            fee = fee_t.fit(overdrawn * D("0.01"), rounded=True)
            if fee < 100:  # minimum overdraft fee
                fee = fee_t.fit(100)
            status = "OVERDRAWN"
        if tier == "P":  # platinum: fee waived
            fee = fee_t.fit(0)
        elif tier == "G":  # gold: 50% discount
            fee = fee_t.fit(fee * D("0.50"), rounded=True)

    return ["BALANCE: " + report_amount.fit(balance),
            "FEE    : " + report_amount.fit(fee),
            "STATUS : " + Alnum(20).fit(status)]
