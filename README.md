# **DIY AI Project: Lottery Strategy & Wheeling Assistant**

Intermediate complexity  
RAG \+ MCP \+ AI Agents

**Project idea:** Build an AI-powered Lottery Analysis and Wheeling Assistant that helps users understand lottery mathematics, construct wheeling systems, analyse number combinations and compare different playing strategies.

The interesting aspect is that this is not simply a lottery number generator. It is a combination of a mathematical engine, a research assistant and an AI agent.

The project would be particularly useful for learning how to combine deterministic algorithms with LLMs, RAG, MCP tools and safety guardrails.

[Lotto heute: Lottozahlen der Ziehung vom 04.02.2026 (Mittwoch)](https://images.openai.com/static-rsc-4/gcpwserazfFpPyD9bQs3h2Vujxg3s0baPzn6GqYRa9YqyNOfTHvSARqq-ou4CNFzX4aL6yKkWD8SVnN3IpbWnh6AKw4SXMA_8tvcfKWGaUIpcisqfeSAlOOcpLDGjc00XjucQrw9dudsoOZIQiBXD1gzKW7yxFzPqtH0UfWTRO8?purpose=inline)  
[Math Examples Collection: Probability with Permutations and Combinations \| Media4Math](https://images.openai.com/static-rsc-4/Cea8R9l5rdmMDjHGXxABL1PEsTojDQ2a6SxGinYEA2brtjB5xtnmrkU3dJd1d13SrdktOrJz61D6eKQb_kUcf4pvIsVncNGLNscWaCrTGtdOAy7NfEtzwuan1w0ydDtc79FemAqZc_LVtmfB1cvmjYSSXj1z9A2IMXLj56yQUew?purpose=inline)  
[Yahoo\!オークション \- ロト6 / 船津式+α予想/電卓攻略用(エクセル版)/...](https://images.openai.com/static-rsc-4/fxdP7ECmSOACriOLIXsMi4tjOKujnwsjR61yKtieLEtA3AQ_iSPTo9kuOv7lDUvT66lCrLZPNJsbJUttL6Xfsqgcow1VkuKDUGxM4pb7OrIB_xptKKJg8NxUedMXp2l64N9OTbkioSPfkbpmqqPRndKmD93mFlrYCb8SeH6_zXk?purpose=inline)  
9

## **1\. Main features**

### **A. Wheeling system generator**

Allow users to create lottery wheeling systems based on their selected numbers.

For example, suppose a user selects 10 numbers for a 6-from-49 lottery.

The application could:

* Generate a full wheel (all possible 6-number combinations).  
* Generate reduced wheels to minimise the number of tickets.  
* Support full, abbreviated and guaranteed-prize wheels.  
* Let users specify a budget or maximum number of tickets.  
* Compare different wheeling strategies.  
* Explain what guarantees a particular wheel actually provides.

**AI contribution:** The LLM interprets requirements and explains results. A deterministic combinatorial engine generates and validates the wheels.

### **B. Odds and probability calculator**

Calculate and explain:

* Probability of matching 2, 3, 4, 5 or 6 numbers.  
* Probability of winning any prize.  
* Probability of winning the jackpot.  
* Expected return, where prize and payout data are available.  
* Probability changes when buying multiple tickets.  
* Differences between independent draws and multiple combinations in one draw.

An especially interesting feature:

**"Can you shorten my odds?"**

The application should explain the difference between:

* Increasing the number of combinations covered.  
* Using a wheeling system.  
* Pooling tickets with other people.  
* Increasing the probability of winning versus increasing the potential share of a prize.

An important mathematical guardrail: no selection strategy can make an individual combination more likely in a fair, independent lottery draw. More distinct combinations can increase the chance of matching, but they also cost more.

### **C. Number grouping assistant**

Suggest ways of organising selected numbers into groups.

Examples:

* Even/odd distributions.  
* Low/high number distributions.  
* Number ranges and coverage.  
* Consecutive-number patterns.  
* Balanced versus random-looking combinations.  
* Overlap between tickets.  
* Historical frequency analysis.

The assistant should distinguish descriptive historical statistics from predictive evidence. Past draws do not make a number more or less likely in the next independent draw.

### **D. Group and syndicate assistant**

Help users organise lottery pools.

Possible features:

* Divide numbers into groups.  
* Allocate combinations between participants.  
* Minimise duplicate tickets.  
* Calculate individual contributions.  
* Calculate proportional prize shares.  
* Compare individual versus syndicate participation.

### **E. Research and additional sources assistant**

Allow the user to ask:

* What are the most useful wheeling algorithms?  
* Are there alternative approaches to reduced wheels?  
* Which mathematical techniques are used in lottery optimisation?  
* Are there open-source libraries for combinatorics?  
* What are the differences between lottery systems in different countries?

The application searches its knowledge base and suggests additional external sources.

## **2\. Technical architecture**

I would deliberately separate the AI layer from the mathematical engine. This is one of the most important architectural decisions in the project.

## **Proposed architecture**

**Frontend — React**

Lottery selection · Wheeling configuration · Results · Explanations

**Backend — Python / FastAPI**

API · Authentication · Business logic · Validation

**AI Agent**

LLM · Tool selection · Reasoning · Explanations

**RAG Engine**

Embeddings · Vector database · Retrieval · Citations

**MCP Server**

Lottery tools · Probability tools · Research tools

**Math Engine**

Combinatorics · Optimisation · Simulations

**Data layer**

PostgreSQL · pgvector · Historical draws · Game rules · External sources

### **Suggested technology stack**

| Component | Technology |
| ----- | ----- |
| Frontend | React \+ TypeScript |
| Backend | Python \+ FastAPI |
| LLM | OpenAI API |
| Agent framework | LangGraph or custom orchestration |
| RAG | LlamaIndex or LangChain |
| Vector database | ChromaDB |
| Relational database | PostgreSQL |
| Optimisation | Google OR-Tools |
| MCP | Python MCP SDK |
| Testing | Pytest |

Google OR-Tools is particularly interesting here because it supports constraint programming and combinatorial optimisation, which can help generate reduced wheeling systems.

OR-Tools+1

## **3\. RAG implementation**

The knowledge base should contain several categories of information.

| Knowledge category | Example documents |
| ----- | ----- |
| Lottery rules | Lotto, EuroMillions, Thunderball |
| Probability | Combinations, permutations, probability theory |
| Wheeling systems | Full wheels, reduced wheels, covering designs |
| Mathematical research | Optimisation algorithms, combinatorial designs |
| Historical information | Draw results and historical statistics |
| Responsible gambling | Gambling Commission guidance, limits and risks |

The RAG assistant should answer questions such as:

* Why does a 10-number wheel require so many tickets?  
* What is a 3-if-6 guarantee?  
* What is the difference between a full and reduced wheel?  
* Which wheeling system offers the best coverage for my budget?  
* Are historical number frequencies useful for predicting future draws?

An important design consideration: lottery rules and historical results should be stored separately from general mathematical knowledge. The former needs regular updating and versioning.

## **4\. MCP implementation**

I would create your own Lottery MCP Server exposing the following tools.

| MCP tool | Responsibility |
| ----- | ----- |
| `get_lottery_rules` | Retrieve current game rules |
| `calculate_odds` | Calculate winning probabilities |
| `generate_combinations` | Generate number combinations |
| `generate_full_wheel` | Generate all possible combinations |
| `generate_reduced_wheel` | Generate optimised reduced wheels |
| `validate_wheel` | Verify coverage guarantees |
| `analyse_number_groups` | Analyse distributions and overlaps |
| `simulate_lottery` | Run statistical simulations |
| `get_historical_draws` | Retrieve historical results |
| `search_external_sources` | Find additional research material |

This gives you an opportunity to learn an important distinction:

* RAG retrieves knowledge.  
* MCP provides access to capabilities and external systems.  
* The LLM decides which tools to invoke.  
* The mathematical engine performs calculations.

For example, a user might ask:

*"I have selected 12 numbers. Can you create a reduced wheel with a budget of £30 and explain the probability of matching at least three numbers?"*

The agent could retrieve relevant wheeling theory through RAG, invoke the wheel-generation and validation tools through MCP, calculate the odds and present the results with explanations.

## **5\. Safety and guardrails**

This project has some particularly interesting opportunities for implementing responsible AI.

I would introduce these safeguards:

| Risk | Guardrail |
| ----- | ----- |
| False predictions | Never claim that historical numbers predict future draws |
| Incorrect odds | Calculate probabilities using deterministic code |
| Misleading guarantees | Validate every wheel before advertising its guarantee |
| Financial risk | Display costs and potential losses |
| Gambling escalation | No encouragement to chase losses or increase spending |
| Hallucinated research | Cite sources and distinguish verified facts from hypotheses |
| Outdated rules | Version game rules and display their effective dates |
| Prompt injection | Treat retrieved documents and external content as untrusted |

One particularly interesting experiment would be to make the LLM explain a mathematically incorrect claim and then have a separate validation layer challenge it.

For example:

*"Number 17 hasn't appeared in 20 draws. Surely it's more likely to appear next time?"*

The assistant should explain why this is the gambler's fallacy for independent draws.

## **6\. Additional sources worth incorporating**

I would make source discovery an actual feature of the application, rather than just a static collection of documents.

These are good starting points:

[Lotto-FAQ: Systemlotto berechnen, Lotto Rechner MELM](https://images.openai.com/static-rsc-4/kiIz6RHwa8d6mYR5aq-cLtjWWT87JJsEvIK7bvsuWB-9UlsU-AkPWOLzLZ75CwSgQtJuVGuHCEwtFxlDsDwKm4PzYlQ63XPfzC26r0tfan-CPPxBAWs_H01BYjuWl8Quuf4fOjS__Y2jrX8B9GffMFTVY1KfJ0uHV1Wg92HRq4A?purpose=inline)

**1\. [Covering Repository](https://coveringrepository.com/?utm_source=chatgpt.com)**

Highly relevant

A specialist repository of mathematical covering designs used in lottery wheeling systems. Particularly useful for reduced wheels and coverage guarantees.

[OR-Tools Insights](https://images.openai.com/static-rsc-4/lCyaQx0e7rBevtYOPbs_Fn_pAUCQJuN_fiR2Wy7lOZFNSos3rfeI3drGNK7z5y_ZHKh67iOgecXADXPGDYG-vlof3dk54LTI3r5kjLuzWiZd2kNova2vofKBEstS3EHPpy0nuJY7mbO8e7qUhwkHVIP_mka9W4GYI5aLIe5ajBY?purpose=inline)

**2\. [Google OR-Tools](https://github.com/google/or-tools/blob/stable/README.md?utm_source=chatgpt.com)**

Highly relevant

Open-source optimisation toolkit. Useful for developing your own reduced-wheel generator and optimisation algorithms.

[Python Science Django Machine Learning Others Data Transparent HQ PNG Download \| FreePNGimg](https://images.openai.com/static-rsc-4/7gGQ-I_1SuL52mBoXRk7knniyMqBVKZomuYTZnQdUr8evfNONHOLBUNo0M7yNPVZPqbj1Q-O5L-CePLKYAshSG8GDDc1ELAzvR_ZRHcmOiYSfKDXBwg5J6WSJiYL5zayfUofLfFqYMphzi18oY-4dAdkEFWwPeaSrs1-vKy1CUk?purpose=inline)

**3\. [PyCSP³](https://pycsp.org/?utm_source=chatgpt.com)**

Constraint satisfaction and optimisation examples. Useful for experimenting with different approaches to number grouping and wheel construction.

[The National Lottery Logo PNG Vector (SVG) Free Download](https://images.openai.com/static-rsc-4/4uWqgq45xkUIcsdIaIqDF8UP7KnjByPbKhQ-HuMEP9kUtMO-xEHpnJm7_DmVUIZbd7qWZPpmc52H4p2neNOvYIbebyQbQ4wG-ESKmwMny7hDshLP9dkc9rLRSRhESQQkXajQ7HKnqQuEbjwYwWJM2jASxIO6yDAZPyp1VCZKfhs?purpose=inline)

**4\. [Allwyn – UK National Lottery](https://www.allwyn.co.uk/insights/double-your-luck-new-lotto-gives-players-two-chances-to-win-more-than-double-the-number-of-millionaires-expected-to-be-made?utm_source=chatgpt.com)**

Official operator information about changes to UK Lotto, game structure and prizes. Important for maintaining accurate game-specific calculations.

[IoM gaming firm has UK licence revoked \- 3FM Isle of Man](https://images.openai.com/static-rsc-4/32Jl3nLc-MVG6NvDzhkXBUDsNQMi0ViA95S_0upjim6vqfrOPI4lmdkIwFKW0IphrYTEeXVsDbKDqG1DxJ-6_tWP5fr-ulL600Wh82MUJ2AdHEvyToFk7EdSseK2NaoNBC5CSVe2k8aY_4DD51tXSGW-rknkAc_oUFKq0h22plU?purpose=inline)

**5\. [UK Gambling Commission](https://www.gamblingcommission.gov.uk/?utm_source=chatgpt.com)**

Regulatory information, consumer protection and responsible gambling guidance.

## **7\. Suggested development roadmap**

I would split this into five milestones, with each one introducing a new AI engineering concept.

| Milestone | Deliverable | Main learning |
| ----- | ----- | ----- |
| 1 | Lottery probability calculator | Combinatorics, Python, testing |
| 2 | Full and reduced wheel generator | Algorithms, optimisation |
| 3 | RAG knowledge assistant | Embeddings, retrieval, citations |
| 4 | Lottery MCP server and AI agent | MCP, tool calling, orchestration |
| 5 | Safety, guardrails and research assistant | Validation, security, evaluations |

Suggested scope  
Approximately 4–6 weeks of part-time development.

## **8\. Example of the finished application**

Here is a representative interaction you could aim to support.

**Lottery Strategy Assistant**

Prototype concept

Example: UK Lotto, six numbers from 1–59

**User request**

I want to select 10 numbers and create a reduced wheel. My budget is £30. I want to maximise the coverage of at least three matching numbers.

**Assistant analysis**

* Selected numbers: 10  
* Possible six-number combinations: 210  
* Budget: £30  
* At £2 per line: 15 combinations

Illustrative calculations, assuming £2 per line and one draw entry.

**Suggested output**

Available combinations

# **210**

Affordable tickets

# **15**

**Recommendations**

1. Generate a 15-line reduced wheel.  
2. Minimise duplicated pair and triple coverage.  
3. Calculate actual coverage guarantees.  
4. Compare with a randomly generated 15-line selection.  
5. Explain the limitations of the result.

The system must not claim a 3-if-6 guarantee unless the generated wheel has passed exhaustive mathematical validation.

## **9\. My recommendation: make this your central engineering challenge**

I particularly like this project because it gives you an opportunity to demonstrate something beyond a typical RAG chatbot.

You will be building a **hybrid AI system**:

* LLM for natural language understanding and explanations.  
* RAG for mathematical knowledge and research.  
* MCP for exposing tools and external data.  
* Algorithms for combinatorial calculations.  
* Optimisation for constructing reduced wheels.  
* Guardrails for preventing misleading claims.  
* Evaluation framework for checking mathematical correctness and AI reliability.

One further feature I'd strongly recommend is a **Wheel Benchmarking Engine**: take several different wheeling algorithms, generate systems for identical inputs, and compare their ticket count, coverage, guarantees and cost. This would make the application considerably more interesting from an engineering perspective.

**A sensible first step:** implement UK Lotto as your initial game, but design the data model so that EuroMillions, Thunderball and international lotteries can be added through configuration rather than rewriting the mathematical engine.

I can also help turn this concept into a proper software project specification, including user stories, architecture diagrams, database schema, MCP tool definitions and a GitHub-ready development backlog.

test
