"""Domain-specific labeled dataset of loan, mortgage, and credit clauses.

Covers 8 classes for supervised multi-class NLP classification and explainability:
- safe_standard
- fee_trap
- prepayment_penalty
- balloon_payment
- variable_rate_risk
- legal_waiver
- collateral_risk
- late_fee_strict
"""

from __future__ import annotations

CLAUSES_BY_LABEL: dict[str, list[str]] = {
    "safe_standard": [
        "Borrower may repay this loan in whole or in part at any time with no prepayment penalty.",
        "There are no application fees, no documentation fees, and no annual fees associated with this loan.",
        "This agreement features a fixed interest rate that will not change during the entire repayment term.",
        "All disputes shall be governed by state and federal lending laws preserving Borrower's right to court review.",
        "This agreement does not require mandatory binding arbitration or waive class action rights.",
        "Scheduled monthly payments remain identical from month one until maturity with no balloon balance due.",
        "Borrower receives a generous grace period of fifteen days from each scheduled monthly due date.",
        "No collateral is required for this unsecured personal installment loan.",
        "Lender will provide an itemized monthly statement showing principal, interest, and remaining balance.",
        "Extra payments made above the scheduled installment are applied directly to reduce the principal balance.",
        "There is no fee to switch payment dates once every twelve months upon written request.",
        "Lender waives any late charge for the first late payment occurring within a twelve-month period.",
        "Interest accrues strictly on the unpaid principal balance using simple monthly compounding.",
        "Borrower may cancel optional credit protection insurance at any time for a prorated refund.",
        "Truth in Lending disclosures clearly list the exact amount financed, finance charge, and total of payments.",
        "The loan proceeds are disbursed directly to Borrower with zero deducted origination fees.",
        "Any overpayment received after final payoff will be refunded to Borrower within ten business days.",
        "Rate lock commitment guarantees the quoted fixed APR for sixty days through scheduled closing.",
        "Co-signer release may be requested after twenty-four consecutive on-time monthly payments.",
        "This contract may be amended only by mutual written agreement signed by both Borrower and Lender.",
        "No refinancing exit fee or yield maintenance surcharge applies if you pay off early.",
        "Automatic ACH payment enrollment earns a 0.25 percent interest rate discount without locking in fees.",
        "Payments are credited on the exact business day received prior to 5:00 PM local time.",
        "Upon full repayment, Lender will record a lien release within thirty days at no extra cost.",
    ],
    "fee_trap": [
        "An origination fee of 4.0% of principal will be deducted from the disbursed loan proceeds at closing.",
        "A non-refundable documentation and administrative processing fee of $495 applies at signing.",
        "Borrower agrees to pay a loan origination fee equal to $1,500 deducted before disbursement.",
        "An upfront underwriting and closing fee of $1,850 is charged regardless of early payoff.",
        "Annual account maintenance fee of $125 is billed on every anniversary date of this agreement.",
        "A funding fee of 5.5% is added to the loan balance and accrues interest over the full term.",
        "Processing fee, wire transfer fee, and setup charge totaling $690 are non-refundable.",
        "Lender charges a recurring monthly servicing fee of $18.95 in addition to principal and interest.",
        "Application and broker placement fees equal to 3.75% of the amount financed apply at closing.",
        "Borrower owes an administrative convenience fee of $12 for every non-ACH payment submitted.",
        "An exit administration fee of $350 will be assessed upon closure of the credit account.",
        "Credit facility commitment fee of 1.25% per annum accrues on all undrawn credit balances.",
        "Upfront points and discount charges equal 2.5% of the mortgage amount due at settlement.",
        "Document preparation fee of $575 and verification charge of $220 are withheld from proceeds.",
        "Lender assesses a $45 paper statement fee annually unless electronic delivery is enabled.",
        "Origination charges are fully earned upon disbursement and never prorated if refinanced.",
        "An account inactivity fee of $75 applies if no draw is made during a twelve-month period.",
        "Debt cancellation program adds a monthly fee equal to 0.89% of the outstanding statement balance.",
        "A foreign transaction surcharge of 3.5% applies to every purchase processed outside the country.",
        "Non-refundable commitment fee of $950 is forfeited if closing is delayed beyond thirty days.",
    ],
    "prepayment_penalty": [
        "If Borrower pays off the loan in full within the first 36 months, a prepayment penalty of 3.0% applies.",
        "Early payoff or refinancing incurs a prepayment penalty equal to six months of unearned interest.",
        "Partial extra payments exceeding 20% of the original balance in any year trigger an early payoff fee.",
        "A yield maintenance charge applies if the loan is terminated prior to the scheduled maturity date.",
        "Prepayment fee equals 4% of the remaining principal balance during year one and 2% during year two.",
        "Refinancing this obligation with another lender within 24 months triggers a $1,200 exit penalty.",
        "Borrower may not prepay more than $5,000 annually without paying a 2.5% curtailment surcharge.",
        "Full prepayment before month 48 requires payment of a step-down penalty fee on unpaid principal.",
        "Rule of 78s interest rebate method applies upon early repayment, preserving front-loaded interest.",
        "Lender charges a termination penalty equal to 5% of outstanding balance if closed early.",
        "Early settlement fee applies unless Borrower keeps the loan open for at least 36 billing cycles.",
        "Any lump sum principal curtailment during the lock-out period is subject to a 3% fee.",
        "Prepayment of the business note incurs a defeasance or make-whole fee calculated at payoff.",
        "Minimum interest clause requires Borrower to pay at least 18 months of interest even if paid off sooner.",
        "Borrower forfeits promotional rebates and owes a 2% early closure fee upon early payoff.",
        "Prepayment penalty applies to both voluntary refinancing and sale of the financed property.",
        "No prepayment is permitted during the first twelve months without Lender written consent and fee.",
        "Early payoff charge is equal to 3.5% of the average daily balance over the preceding quarter.",
    ],
    "balloon_payment": [
        "This agreement includes a final balloon payment of $3,200 due upon maturity in month 60.",
        "A large lump-sum balloon balance representing 35% of original principal is payable on the final date.",
        "Regular monthly installments do not fully amortize the loan, leaving a $14,500 residual balance.",
        "Borrower must pay the remaining $85,000 unpaid principal in one final balloon installment.",
        "Maturity payment: all remaining principal and accrued interest come due in full in month 36.",
        "Low monthly payments are offset by a mandatory $9,800 end-of-term payoff obligation.",
        "Unless refinanced at prevailing rates, a balloon balance of $22,000 is due at the end of year five.",
        "Interest-only payments apply for 59 months followed by 100% principal repayment in month 60.",
        "Residual value payoff of $16,400 must be settled in cash or rolled into a new approved contract.",
        "This note is partially amortizing based on a 30-year schedule but matures with a balloon in 7 years.",
        "Final installment is substantially larger than prior monthly payments due to the balloon structure.",
        "Lender is under no obligation to refinance the balloon balance due on the maturity date.",
        "A lump sum of $6,750 remains unpaid after fifty-nine scheduled regular monthly installments.",
        "Failure to satisfy the end-of-term balloon amount constitutes an immediate event of default.",
        "Balloon repayment feature reduces monthly cash flow while concentrating risk at loan maturity.",
        "Remaining unamortized principal of $12,000 becomes payable in full upon the final due date.",
    ],
    "variable_rate_risk": [
        "After the initial 60-month introductory period, the interest rate may reset annually based on SOFR.",
        "This is a 5/1 adjustable-rate mortgage whose monthly payments can rise substantially upon rate reset.",
        "Variable APR equals the Prime Rate plus a margin of 6.99% and adjusts quarterly without notice.",
        "The introductory rate of 5.45% expires after 12 months and reverts to a variable rate up to 24.99%.",
        "Interest rate may increase by up to 2.0% at the first reset with a lifetime maximum rate cap of 10.45%.",
        "No lifetime interest rate ceiling applies to adjustments following the promotional period.",
        "Penalty APR of 29.99% may be triggered indefinitely if a single payment is sixty days overdue.",
        "Negative amortization may occur if minimum payments fail to cover accruing variable interest.",
        "Lender reserves the right to adjust the index margin or reprice the variable APR on future balances.",
        "Adjustable rate loan recalculates every six months according to Treasury bill index fluctuations.",
        "Teaser rate of 0% applies only for 6 months; deferred interest accrues retroactively if unpaid.",
        "Step-up interest schedule automatically raises the borrowing rate from 6% to 11.5% in year three.",
        "Floating interest rate compounds daily and fluctuates with benchmark market interest rates.",
        "Payment shock warning: at the maximum rate cap, monthly payments could increase by more than 45%.",
        "Promotional APR converts automatically to the standard variable purchase APR after expiration.",
        "Future interest resets are governed by the 1-year CMT index plus a lender margin of 3.25%.",
        "Credit line rate is indexed and may climb without limit during inflationary rate environments.",
        "Temporary buydown ends after month twenty-four, exposing Borrower to the full adjustable note rate.",
    ],
    "legal_waiver": [
        "Any dispute arising from this agreement shall be resolved exclusively through mandatory binding arbitration.",
        "Borrower waives the right to participate in any class action lawsuit or consolidated arbitration.",
        "By signing this note, Borrower knowingly waives the constitutional right to a trial by jury.",
        "Confession of judgment clause authorizes Lender to obtain a court judgment without prior notice.",
        "Borrower waives statutory rights to presentment, demand, protest, and notice of dishonor.",
        "All legal proceedings must be brought exclusively in Lender's home state forum regardless of residence.",
        "Unilateral modification clause permits Lender to revise contract terms upon fifteen days notice.",
        "Borrower waives the right to seek punitive, consequential, or exemplary damages in any dispute.",
        "Claims must be filed individually in private arbitration within twelve months or are permanently barred.",
        "Lender may assign, transfer, or sell this debt obligation without Borrower's consent or approval.",
        "Borrower irrevocably grants power of attorney to Lender for executing lien perfection documents.",
        "Severability and arbitration opt-out requires certified mail written notice within thirty days.",
        "Dispute resolution prohibits discovery procedures available in ordinary civil court litigation.",
        "Borrower agrees to pay Lender's full attorneys' fees and collection costs regardless of claim size.",
        "Governing law waives Borrower state consumer protection caps where preempted by federal charter.",
        "Binding arbitration award is final with strictly limited rights to judicial appeal or review.",
    ],
    "collateral_risk": [
        "Cross-collateralization: the financed vehicle secures all other present or future debts owed to Lender.",
        "Borrower grants Lender a blanket UCC-1 lien over all business inventory, equipment, and receivables.",
        "Personal guarantee makes Borrower's personal residence and savings liable for business loan default.",
        "Right of offset permits Lender to withdraw overdue amounts directly from any deposit account held there.",
        "Collateral securing this credit line also backs every future credit card or note issued by affiliates.",
        "Lender may repossess the pledged vehicle without prior court order upon any event of default.",
        "Borrower must maintain comprehensive collision insurance naming Lender as loss payee or face force-placed coverage.",
        "Default under any unrelated obligation to Lender triggers cross-default acceleration of this loan.",
        "Second-lien mortgage places home equity at risk of foreclosure in the event of missed payments.",
        "Pledged investment portfolio securities may be liquidated automatically during a margin call.",
        "Guarantor waives subrogation and agrees to pay immediately upon Borrower's first missed installment.",
        "Force-placed hazard insurance purchased by Lender may cost substantially more and cover less.",
        "Security interest extends to all after-acquired equipment, fixtures, and replacement parts.",
        "Vehicle tracker or starter-interrupt device may be installed as a condition of financing approval.",
        "If collateral value drops below loan-to-value threshold, Borrower must post additional cash collateral.",
        "Default allows acceleration declaring the entire remaining loan principal immediately due in full.",
    ],
    "late_fee_strict": [
        "Any installment received after the 5-day grace period incurs a late fee of $45 or 5% of the payment.",
        "Zero grace period applies; payments arriving one day past the due date incur immediate late penalties.",
        "Late charge of $39 applies on the first delinquency and rises to $49 for subsequent late payments.",
        "Returned check or failed ACH debit fee of $40 applies on each rejected payment attempt.",
        "Over-limit fee of $35 may be assessed every billing cycle balance exceeds the approved credit limit.",
        "Short grace window of 3 days followed by a default surcharge of 7.5% on the overdue installment.",
        "Consecutive late payments trigger a mandatory default interest rate surcharge of 5% above base APR.",
        "Late fees accrue interest at the contract APR if not paid within the same billing cycle.",
        "Collection agency referral fee equal to 25% of unpaid balance is added upon delinquency.",
        "A $50 late assessment applies automatically whenever minimum payment is not cleared by noon.",
        "Two missed payments within twelve months accelerate the full remaining balance immediately.",
        "Grace period is eliminated if Borrower incurs more than one late payment in any six-month span.",
        "Daily delinquency penalty of $10 accrues for each day an installment remains past due.",
        "Late payment penalty applies even if the payment was initiated on time but delayed by bank clearing.",
        "Dishonored payment triggers both a $35 NSF fee and retroactive cancellation of autopay discounts.",
        "Failure to receive a monthly bill does not excuse late charges or shorten the five-day grace window.",
    ],
}

LABELS: list[str] = list(CLAUSES_BY_LABEL.keys())


def get_clause_dataset() -> tuple[list[str], list[str]]:
    texts: list[str] = []
    labels: list[str] = []
    for label, samples in CLAUSES_BY_LABEL.items():
        for s in samples:
            texts.append(s)
            labels.append(label)
    return texts, labels
