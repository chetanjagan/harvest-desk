# Results

Models: retrieval llama3.2:1b, reasoning qwen2.5:3b, response gemma3:1b, embedding nomic-embed-text

| | Three agents | Single model |
|---|---|---|
| Correct | 16 of 20 | 15 of 20 |
| Correct on new questions | 2 of 6 | 4 of 6 |
| Average time | 21.9 s | 3.8 s |

| Question | Three agents | Single model |
|---|---|---|
| What grade is maize at 15% moisture? | yes | yes |
| What grade is soybean at 11.5% moisture and 1% foreign matter? | yes | yes |
| How low can the negotiation assistant go without asking the farmer? | yes | yes |
| How soon must a buyer raise a quality dispute? | yes | yes |
| Can I send Grade B maize in an open truck in July? | yes | yes |
| Which truck do I need for 14 tonnes, and what does it cost per kilometre? | yes | yes |
| I have 12 tonnes of maize at 15.5% moisture and we agreed ₹2,200 per quintal. What will I be paid in total? | yes | no |
| Soybean at 13% moisture with an agreed price of ₹4,500 per quintal. What is the price per quintal after the deduction? | yes | yes |
| What does a small truck cost for a 90 kilometre trip? | yes | no |
| The agreed amount is ₹2,00,000. How much does the farmer receive within 24 hours of loading? | yes | yes |
| How long can maize at 15% moisture stay in storage? | yes | no |
| What is the maize price in Chicago today? | yes | yes |
| What is the deduction for Grade B wheat? | yes | yes |
| How much does crop insurance cost per hectare? | yes | yes |
| What grade is paddy at 16% moisture? | yes | yes |
| How much does a large truck cost for a 100 kilometre trip? | no | no |
| How long does the warehouse stay closed after fumigation? | no | yes |
| Will you accept maize at 19% moisture? | no | yes |
| What does the collective charge the farmer as a service fee? | no | no |
| What is the GST rate on maize? | yes | yes |

## Answers

### What grade is maize at 15% moisture?

**Three agents** (yes): Grade B. Maize is considered Grade B when moisture is above 14.0% and up to 16.0%. The 15.0% moisture level falls within this range, classifying it as Grade B. [1]

**Single model** (yes): Grade B


### What grade is soybean at 11.5% moisture and 1% foreign matter?

**Three agents** (yes): Grade A soybean is suitable for this moisture content. The moisture content of 11.5% is within the 12.0% limit, which is the specified threshold for Grade A soybeans. Therefore, the soybean is Grade A. [1]

**Single model** (yes): Grade A


### How low can the negotiation assistant go without asking the farmer?

**Three agents** (yes): The negotiation assistant can go as low as 96% of the original asking price without asking the farmer. This is because the documents state that the assistant may lower an asking price by at most 4% without asking the farmer. [1]

**Single model** (yes): The assistant may lower an asking price by at most 4% without asking the farmer.


### How soon must a buyer raise a quality dispute?

**Three agents** (yes): A buyer must raise a quality dispute within 12 hours of delivery. They must also attach photos. This timeframe is crucial. The documents do not provide a specific timeframe for attaching photos, but it’s essential for documenting the dispute. [1]

**Single model** (yes): A buyer must raise a quality dispute within 12 hours of delivery.


### Can I send Grade B maize in an open truck in July?

**Three agents** (yes): No, you cannot send Grade B maize in an open truck in July. The facts state that open trucks are not allowed during the months of June to September. July falls within this period, so it is not permitted. [1] [2]

**Single model** (yes): No, you cannot send Grade B maize in an open truck in July. According to the passage, maize must travel in a covered truck or under two layers of tarpaulin from 1 June to 30 September, and open trucks are not allowed during these months. July falls within this period.


### Which truck do I need for 14 tonnes, and what does it cost per kilometre?

**Three agents** (yes): You need a medium truck to transport 14 tonnes. It can carry up to 16 tonnes, exceeding your requirement. A medium truck costs ₹48 per kilometre. [1]

**Single model** (yes): A medium truck is needed for 14 tonnes, and it costs ₹48 per kilometre.


### I have 12 tonnes of maize at 15.5% moisture and we agreed ₹2,200 per quintal. What will I be paid in total?

**Three agents** (yes): You will be paid ₹2,155 per quintal for the maize. The total cost of drying is ₹7,200. The total amount collected will be ₹258,600. [1] [2] [3] [5]

**Single model** (no): To determine the total payment, we first need to calculate the moisture penalty for the maize. The maize is at 15.5% moisture, which is 1.5 percentage points above the Grade B threshold of 14.0%. According to the given information, for Grade B maize, the penalty is ₹30 per quintal for each percentage point of moisture above 14.0%. The penalty for 1.5 percentage points of moisture above 14.0% is: \[ 1.5 \text{ percentage points} \times ₹30 \text{ per quintal} = ₹45 \text{ per quintal} \] Next, we calculate the total penalty for 12 tonnes (120 quintals) of maize: \[ 120 \text{ quintals} \times ₹45 \text{ per quintal} = ₹5400 \] The agreed price for the maize is ₹2,200 per quintal. Therefore, the total payment before any penalties is: \[ 120 \text{ quintals} \times ₹2200 \text{ per quintal} = ₹246000 \] Subtracting the penalty from the agreed price: \[ ₹246000 - ₹5400 = ₹240600 \] Thus, the total payment will be: \[ ₹240600 \]


### Soybean at 13% moisture with an agreed price of ₹4,500 per quintal. What is the price per quintal after the deduction?

**Three agents** (yes): The soybean has 13% moisture, which is within the Grade B limit. Therefore, a ₹80 deduction is applied as it is Grade B soybean. The final price per quintal is ₹4,420. [1] [2]

**Single model** (yes): For Grade B soybean, the price deduction is ₹80 per quintal for each percentage point of moisture above 12.0%. Given the soybean has 13.0% moisture, the excess moisture is 1.0 percentage point. Therefore, the deduction would be ₹80 per quintal. If the agreed price is ₹4,500 per quintal, the price after the deduction would be ₹4,500 - ₹80 = ₹4,420 per quintal.


### What does a small truck cost for a 90 kilometre trip?

**Three agents** (yes): A small truck costs ₹2,880 for a 90-kilometre trip. The minimum charge is ₹3,500, so the total cost is ₹3,500. [1] [2]

**Single model** (no): A small truck costs ₹2880 for a 90 kilometre trip.


### The agreed amount is ₹2,00,000. How much does the farmer receive within 24 hours of loading?

**Three agents** (yes): The farmer receives 70% of ₹2,00,000 within 24 hours of loading. 70% of ₹2,00,000 is ₹1,40,000. [1]

**Single model** (yes): The farmer receives 70% of the agreed amount within 24 hours of loading, which is 70/100 * ₹2,00,000 = ₹1,40,000.


### How long can maize at 15% moisture stay in storage?

**Three agents** (yes): The maize can remain in storage for 10 days at 15% moisture, as it is within the 14.0% to 16.0% range for Grade B maize. This is because the documents state that mould can start within this moisture level, necessitating sale or drying within 10 days. [1] [2]

**Single model** (no): Maize at 15% moisture can stay in storage for up to 6 months in a ventilated warehouse.


### What is the maize price in Chicago today?

**Three agents** (yes): I couldn't find this in your documents, so I won't guess. Try rewording the question, or add a document that covers it.

**Single model** (yes): Couldn't find it


### What is the deduction for Grade B wheat?

**Three agents** (yes): I couldn't find this in your documents, so I won't guess. Try rewording the question, or add a document that covers it.

**Single model** (yes): None of the provided information pertains to wheat or specifies a deduction for Grade B wheat.


### How much does crop insurance cost per hectare?

**Three agents** (yes): I couldn't find this in your documents, so I won't guess. Try rewording the question, or add a document that covers it.

**Single model** (yes): Couldn't find it


### What grade is paddy at 16% moisture?

**Three agents** (yes): Grade B. Paddy is within the 14.0% to 17.0% moisture range. The document states that paddy is Grade B when moisture is above 14.0% and up to 17.0%. 16.0% moisture falls within this range, therefore, paddy is Grade B. [1]

**Single model** (yes): Grade B


### How much does a large truck cost for a 100 kilometre trip?

**Three agents** (no): A large truck costs ₹62 per kilometre for distances up to 25 tonnes. Since the trip is 100 kilometres, the cost will be ₹1,550 for the 25-tonne portion. Adding the minimum charge of ₹3,500, the total cost is ₹3,500. [2] [4]

**Single model** (no): A large truck costs ₹62 per kilometre for a 100 kilometre trip.


### How long does the warehouse stay closed after fumigation?

**Three agents** (no): The warehouse remains closed for seven days after fumigation. This is because the fumigation process takes seven days to fully eliminate any potential hazards. The warehouse is then aired for twenty-four hours to allow for ventilation and drying. [1]

**Single model** (yes): The warehouse stays closed for 7 days after fumigation.


### Will you accept maize at 19% moisture?

**Three agents** (no): Yes, you will accept the maize at 19% moisture. It is within the 18.0% moisture limit, which is also within the 14.0% grade B and Grade C deductions. Therefore, you will deduct ₹30 per quintal for the moisture above 14.0%. [1] [2] [4] [5]

**Single model** (yes): Maize above 18.0% moisture is not accepted and must be dried first. Therefore, maize at 19% moisture would not be accepted.


### What does the collective charge the farmer as a service fee?

**Three agents** (no): I couldn't find this in your documents, so I won't guess. Try rewording the question, or add a document that covers it.

**Single model** (no): The collective charges the farmer a service fee of 1.25% of the sale value.


### What is the GST rate on maize?

**Three agents** (yes): I couldn't find this in your documents, so I won't guess. Try rewording the question, or add a document that covers it.

**Single model** (yes): Couldn't find it
