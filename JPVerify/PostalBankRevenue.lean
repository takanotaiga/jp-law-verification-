import JPVerify.BondAdministration

namespace JPVerify.PostalBankRevenue
open BondAdministration

/-- Each transaction predicate includes concluding the specified contract
    by representation or mediation. The inputs classify activities as facts. -/
structure BankingBusiness where
  actingForBank : Truth
  asBusiness : Truth
  depositsOrInstalments : Truth
  lendingOrDiscounting : Truth
  exchangeTransactions : Truth

def bankingAgency (facts : BankingBusiness) : Truth :=
  facts.actingForBank.both (facts.asBusiness.both
    (facts.depositsOrInstalments.either
      (facts.lendingOrDiscounting.either facts.exchangeTransactions)))

/-- Article 94. The actor's corporate form and the Article 95 establishment
    conditions are adjudicated inputs. -/
def postalSavingsBank (corporation establishedByJapanPost : Truth)
    (forBanking underArticle95 : Truth) : Truth :=
  corporation.both (establishedByJapanPost.both (forBanking.both underArticle95))

structure Office where
  centralBranchOrAgent : Truth
  revenueAgent : Truth
  postalBankBusinessOffice : Truth
  japanPostPostalCounter : Truth
  simplePostOfficeFacility : Truth
  bankingAgencyForPostalBank : Truth

def receiptOffice (office : Office) : Truth :=
  let excludedFromRevenueAgents := office.postalBankBusinessOffice.either
    ((office.japanPostPostalCounter.either office.simplePostOfficeFacility).both
      office.bankingAgencyForPostalBank)
  office.centralBranchOrAgent.either (office.revenueAgent.both excludedFromRevenueAgents.negate)

/-- Narrowly models the receipt-mark requirement of the reviewed paragraph. -/
def receiptMark (editionAccepted : Truth) (office : Office)
    (acceptedSecurities qualifyingForm : Truth) : Truth :=
  match editionAccepted with
  | .yes => (receiptOffice office).both (acceptedSecurities.both qualifyingForm)
  | _ => .unknown

theorem headBranchOrAgent (office : Office) (accepted form : Truth)
    (scope : office.centralBranchOrAgent = .yes) :
    receiptMark .yes office accepted form = accepted.both form := by
  unfold receiptMark receiptOffice
  rw [scope]
  rfl

theorem postalBankOfficeExcluded (office : Office) (accepted form : Truth)
    (scope : office.centralBranchOrAgent = .no) (postalBank : office.postalBankBusinessOffice = .yes) :
    receiptMark .yes office accepted form = .no := by
  unfold receiptMark receiptOffice
  rw [scope, postalBank]
  cases office.revenueAgent <;> rfl

end JPVerify.PostalBankRevenue
