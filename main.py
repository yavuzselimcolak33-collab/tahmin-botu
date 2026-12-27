import argparse
import asyncio
import itertools
import logging
import os
import sys
from datetime import datetime, timezone
from typing import Literal

import dotenv

# Runtime helpers (env validation, banners, dependency-warning suppression).
from bot_helpers import (
    _is_real_env,
    check_environment,
    print_run_summary_banner,
    print_startup_banner,
    silence_noisy_dependencies,
)

silence_noisy_dependencies()

from forecasting_tools import (
    AskNewsSearcher,
    BinaryQuestion,
    ForecastBot,
    GeneralLlm,
    MetaculusClient,
    MetaculusQuestion,
    MultipleChoiceQuestion,
    NumericDistribution,
    NumericQuestion,
    DateQuestion,
    DatePercentile,
    Percentile,
    ConditionalQuestion,
    ConditionalPrediction,
    PredictionTypes,
    PredictionAffirmed,
    BinaryPrediction,
    PredictedOptionList,
    ReasonedPrediction,
    SmartSearcher,
    clean_indents,
    structure_output,
)

dotenv.load_dotenv()
logger = logging.getLogger(__name__)


# ================================ BOT AYARLARI ================================
# Bu blok şablona bizim eklediğimiz kısım. Model adları OpenRouter adlarıdır ve
# 1 Aralık 2026'da https://openrouter.ai/api/v1/models listesinden doğrulandı.
# Fiyatlar milyon token başına (giriş $ / çıkış $).
#
# Neden bu seçimler (FutureEval Bahar 2026 sonuçları):
#   - Başarıyı en çok model seçimi belirliyor -> güncel, güçlü modeller.
#   - Yüksek akıl yürütme ("high") 8 karşılaştırmanın 8'inde standarttan iyiydi.
#   - Birbirini tamamlayan iki modelin birleşimi tek modelden iyi -> GPT + Claude.
#   - Birden çok araştırma kaynağı kullanan botlar daha iyi skor aldı.
MODEL_PROFILLERI: dict[str, tuple[str, str]] = {
    # İki model de 2$ / 10$
    "ekonomik": (
        "openrouter/openai/gpt-6.2-sol",
        "openrouter/anthropic/claude-sonnet-5.5",
    ),
    # İki model de 8$ / 40$ (yaklaşık 4 kat pahalı)
    "guclu": (
        "openrouter/openai/gpt-6.2-astra",
        "openrouter/anthropic/claude-fable-5.2",
    ),
}
# Profil ve tahmin sayısı .env dosyasından da değiştirilebilir.
MODEL_PROFILI = os.getenv("BOT_MODEL_PROFILI", "ekonomik").strip().lower()
# Soru başına tahmin sayısı. Tahminler iki model arasında sırayla dağıtılır ve
# sonuçların medyanı alınır (2 -> 1 GPT + 1 Claude; 4 -> 2 GPT + 2 Claude).
# Gerçek maliyet (2 Aralık 2026): 2 tahminle soru başına ~0,04$, 4 tahminle ~0,07$.
# Şimdilik 2: 5$'lık bakiye ocaktaki ücretsiz kredilere kadar yetsin. Kredi gelince 4 yapın.
TAHMIN_SAYISI = int(os.getenv("BOT_TAHMIN_SAYISI", "2"))
# Yanıtları yapılandırılmış biçime çeviren ve araştırmayı özetleyen ucuz model (0,1$ / 0,5$).
YARDIMCI_MODEL = "openrouter/anthropic/claude-haiku-5.5"
# Web araması yapan araştırma modeli (3$ / 15$ + arama başına yaklaşık 0,005$).
# Not: Metaculus'un bağışladığı krediler yalnızca OpenAI, Anthropic ve Google'ı kapsıyor.
# Kapatmak için None yapın.
WEB_ARASTIRMA_MODELI: str | None = "openrouter/perplexity/sonar-pro"


def _tahminci_llm(model: str) -> GeneralLlm:
    """Yüksek akıl yürütmeli tahminci model."""
    return GeneralLlm(
        model=model,
        temperature=None,  # akıl yürütme modelleri sıcaklık ayarını kabul etmiyor
        reasoning_effort="high",
        max_tokens=32000,  # akıl yürütme dahil üst sınır: çağrı başına maliyet tavanı
        timeout=480,
        allowed_tries=2,
    )


def _asknews_var_mi() -> bool:
    return (
        _is_real_env("ASKNEWS_CLIENT_ID") and _is_real_env("ASKNEWS_SECRET")
    ) or _is_real_env("ASKNEWS_API_KEY")


class TahminBotu(ForecastBot):
    """
    Metaculus'un Fall 2026 şablon botundan (FallTemplateBot2026) türetildi.
    Eklediklerimiz: güncel model profilleri, iki modelli tahmin birleşimi
    (GPT + Claude, medyan) ve çok kaynaklı araştırma (AskNews + Perplexity).
    Aşağıdaki İngilizce açıklama şablondan aynen alındı.

    This is the template bot for the Fall 2026 FutureEval Bot Tournament.
    This is a copy of what is used by Metaculus to run the Metac Bots in our benchmark, provided as a template for new bot makers.
    This template is given as-is, and is use-at-your-own-risk.
    We have covered most test cases in forecasting-tools it may be worth double checking key components locally.
    So far our track record has been 1 mentionable bug per season (affecting forecasts for 1-2% of total questions)

    This bot is identical to SummerTemplateBot2026.

    The main entry point of this bot is `bot.forecast_on_tournament(tournament_id)` in the parent class.
    See the script at the bottom of the file for more details on how to run the bot.
    Ignoring the finer details, the general flow is:
    - Load questions from Metaculus
    - For each question
        - Execute run_research a number of times equal to research_reports_per_question
        - Execute respective run_forecast function `predictions_per_research_report * research_reports_per_question` times
        - Aggregate the predictions
        - Submit prediction (if publish_reports_to_metaculus is True)
    - Return a list of ForecastReport objects

    Alternatively, you can use the MetaculusClient to make a custom filter of questions to forecast on
    and forecast them with `bot.forecast_questions(questions)`

    Only the research and forecast functions need to be implemented in ForecastBot subclasses,
    though you may want to override other ForecastBot functions.
    In this example, you can change the prompts to be whatever you want since,
    structure_output uses an LLM to intelligently reformat the output into the needed structure.

    By default (i.e. 'tournament' mode), when you run this script, it will forecast on any open questions in the
    primary bot tournament and MiniBench. If you want to forecast on only one or the other, you can remove one
    of them from the 'tournament' mode code at the bottom of the file.

    You can experiment with what models work best with your bot by using the `llms` parameter when initializing the bot.
    You can initialize the bot with any number of models. For example,
    ```python
    my_bot = MyBot(
        ...
        llms={  # choose your model names or GeneralLlm llms here, otherwise defaults will be chosen for you
            "default": GeneralLlm(
                model="openrouter/openai/gpt-4o", # "anthropic/claude-sonnet-4-20250514", etc (see docs for litellm)
                temperature=0.3,
                timeout=40,
                allowed_tries=2,
            ),
            "summarizer": "openai/gpt-4o-mini",
            "researcher": "asknews/news-summaries",
            "parser": "openai/gpt-4o-mini",
        },
    )
    ```

    Then you can access the model in custom functions like this:
    ```python
    research_strategy = self.get_llm("researcher", "model_name")
    if research_strategy == "asknews/news-summaries":
        ...
    # OR
    summarizer = await self.get_llm("summarizer", "llm").invoke(prompt)
    # OR
    reasoning = await self.get_llm("default", "llm").invoke(prompt)
    ```

    If you end up having trouble with rate limits and want to try a more sophisticated rate limiter try:
    ```python
    from forecasting_tools import RefreshingBucketRateLimiter
    rate_limiter = RefreshingBucketRateLimiter(
        capacity=2,
        refresh_rate=1,
    ) # Allows 1 request per second on average with a burst of 2 requests initially. Set this as a class variable
    await self.rate_limiter.wait_till_able_to_acquire_resources(1) # 1 because it's consuming 1 request (use more if you are adding a token limit)
    ```
    Additionally OpenRouter has large rate limits immediately on account creation
    """

    _max_concurrent_questions = (
        1  # Set this to whatever works for your search-provider/ai-model rate limits
    )
    _concurrency_limiter = asyncio.Semaphore(_max_concurrent_questions)
    _structure_output_validation_samples = 2
    _tahminci_sayaci = itertools.count()

    ##################################### MODELLER (bizim ekleme) #####################################

    @classmethod
    def _llm_config_defaults(cls) -> dict[str, str | GeneralLlm | None]:
        if not _is_real_env("OPENROUTER_API_KEY"):
            # OpenRouter anahtarı yoksa kütüphanenin varsayılanları kullanılır (eski modeller).
            defaults = super()._llm_config_defaults()
            defaults["default_2"] = None
            return defaults
        model_1, model_2 = MODEL_PROFILLERI[MODEL_PROFILI]
        return {
            "default": _tahminci_llm(model_1),
            "default_2": _tahminci_llm(model_2),
            "summarizer": GeneralLlm(model=YARDIMCI_MODEL, temperature=0.3),
            "researcher": cls._arastirma_kaynaklari_aciklamasi(),
            "parser": GeneralLlm(model=YARDIMCI_MODEL, temperature=0.3),
        }

    def _siradaki_tahminci(self) -> GeneralLlm:
        """Tahminleri modeller arasında sırayla dağıtır (GPT, Claude, GPT, Claude...)."""
        tahminciler = [self.get_llm("default", "llm")]
        if self._llms.get("default_2") is not None:
            tahminciler.append(self.get_llm("default_2", "llm"))
        return tahminciler[next(self._tahminci_sayaci) % len(tahminciler)]

    ##################################### RESEARCH #####################################

    @staticmethod
    def _arastirma_kaynaklari_aciklamasi() -> str:
        kaynaklar = []
        if _asknews_var_mi():
            kaynaklar.append("asknews/news-summaries")
        if WEB_ARASTIRMA_MODELI:
            kaynaklar.append(WEB_ARASTIRMA_MODELI)
        return " + ".join(kaynaklar) or "no_research"

    async def _cok_kaynakli_arastirma(self, question: MetaculusQuestion) -> str:
        """AskNews ve Perplexity'yi paralel çalıştırır. Başarısız olan kaynak atlanır."""
        gorevler: dict = {}
        if _asknews_var_mi():
            gorevler["AskNews news summaries"] = (
                AskNewsSearcher().call_preconfigured_version(
                    "asknews/news-summaries", question.question_text
                )
            )
        if WEB_ARASTIRMA_MODELI:
            web_arastirmaci = GeneralLlm(
                model=WEB_ARASTIRMA_MODELI,
                temperature=0.1,
                web_search_options={"search_context_size": "high"},
                timeout=180,
                allowed_tries=2,
            )
            gorevler["Perplexity Sonar Pro web search"] = web_arastirmaci.invoke(
                self._get_research_prompt(question, WEB_ARASTIRMA_MODELI)
            )
        if not gorevler:
            logger.warning(
                "No research source configured; forecasting without research."
            )
            return ""

        sonuclar = await asyncio.gather(*gorevler.values(), return_exceptions=True)
        bolumler = []
        for kaynak, sonuc in zip(gorevler.keys(), sonuclar):
            if isinstance(sonuc, BaseException):
                logger.warning(
                    f"Research source '{kaynak}' failed for {question.page_url}: {sonuc}"
                )
            elif isinstance(sonuc, str) and sonuc.strip():
                bolumler.append(f"## Source: {kaynak}\n{sonuc.strip()}")
        research = "\n\n".join(bolumler)
        if not research:
            logger.warning(
                f"All research sources failed for {question.page_url}; forecasting without research."
            )
        logger.info(f"Found Research for URL {question.page_url}:\n{research}")
        return research

    async def run_research(self, question: MetaculusQuestion) -> str:
        async with self._concurrency_limiter:
            if _is_real_env("OPENROUTER_API_KEY"):
                return await self._cok_kaynakli_arastirma(question)
            # OpenRouter yoksa şablonun tek kaynaklı araştırması:
            research = ""
            researcher = self.get_llm("researcher")

            prompt = self._get_research_prompt(question, researcher)

            if isinstance(researcher, GeneralLlm):
                research = await researcher.invoke(prompt)
            elif (
                researcher == "asknews/news-summaries"
                or researcher == "asknews/deep-research/low-depth"
                or researcher == "asknews/deep-research/medium-depth"
                or researcher == "asknews/deep-research/high-depth"
            ):
                research = await AskNewsSearcher().call_preconfigured_version(
                    researcher, prompt
                )
            elif researcher.startswith("smart-searcher"):
                model_name = researcher.removeprefix("smart-searcher/")
                searcher = SmartSearcher(
                    model=model_name,
                    temperature=0,
                    num_searches_to_run=2,
                    num_sites_per_search=10,
                    use_advanced_filters=False,
                )
                research = await searcher.invoke(prompt)
            elif not researcher or researcher == "None" or researcher == "no_research":
                research = ""
            else:
                research = await self.get_llm("researcher", "llm").invoke(prompt)
            logger.info(f"Found Research for URL {question.page_url}:\n{research}")
            return research

    @staticmethod
    def _get_research_prompt(
        question: MetaculusQuestion, researcher: str | GeneralLlm
    ) -> str:
        if GeneralLlm.to_model_name(researcher) == "asknews/news-summaries":
            return question.question_text

        prompt = clean_indents(
            f"""
            You are an assistant to a superforecaster.
            The superforecaster will give you a question they intend to forecast on.
            To be a great assistant, you generate a concise but detailed rundown that covers:
            1. The latest news and official data relevant to the question. Give the date of every item, and say clearly if your most recent information is more than a few days old.
            2. Any official forecasts, outlooks, schedules, polls or market prices that cover the period the question is about.
            3. Historical base rates: how often this kind of outcome happened in comparable past periods, with the numbers.
            4. Whether the question would resolve Yes or No based on current information.
            You do not produce forecasts yourself.

            Today is {datetime.now().strftime("%Y-%m-%d")}.

            Question:
            {question.question_text}

            This question's outcome will be determined by the specific criteria below:
            {question.resolution_criteria}

            {question.fine_print}
            """
        )
        return prompt

    ##################################### BINARY QUESTIONS #####################################

    async def _run_forecast_on_binary(
        self, question: BinaryQuestion, research: str
    ) -> ReasonedPrediction[float]:
        prompt = clean_indents(
            f"""
            You are a professional forecaster interviewing for a job.

            Your interview question is:
            {question.question_text}

            Question background:
            {question.background_info}


            This question's outcome will be determined by the specific criteria below. These criteria have not yet been satisfied:
            {question.resolution_criteria}

            {question.fine_print}


            Your research assistant says:
            {research}

            Today is {datetime.now().strftime("%Y-%m-%d")}.

            Before answering you write:
            (a) The time left until the outcome to the question is known.
            (b) The status quo outcome if nothing changed.
            (c) A brief description of a scenario that results in a No outcome.
            (d) A brief description of a scenario that results in a Yes outcome.

            You write your rationale remembering that good forecasters start from the historical base rate for this kind of event and then adjust it for the specific current evidence.
            For questions about whether something happens on or by a specific date, "nothing happens" is not automatically the status quo: if such events happen regularly (for example weather, routine publications or recurring activity), the base rate is the status quo.
            Do not drift toward 50% out of caution when the evidence points clearly one way.
            {self._get_conditional_disclaimer_if_necessary(question)}

            The last thing you write is your final answer as: "Probability: ZZ%", 0-100
            """
        )

        return await self._binary_prompt_to_forecast(question, prompt)

    async def _binary_prompt_to_forecast(
        self,
        question: BinaryQuestion,
        prompt: str,
    ) -> ReasonedPrediction[float]:
        tahminci = self._siradaki_tahminci()
        reasoning = await tahminci.invoke(prompt)
        logger.info(
            f"Reasoning ({tahminci.model}) for URL {question.page_url}: {reasoning}"
        )
        parsing_instructions = clean_indents(
            f"""
            The text given to you is trying to give a probability forecast for a binary question.
            {self._create_resolved_question_parsing_message()}
            """
        )
        binary_prediction: BinaryPrediction = await structure_output(
            reasoning,
            BinaryPrediction,
            model=self.get_llm("parser", "llm"),
            num_validation_samples=self._structure_output_validation_samples,
            additional_instructions=parsing_instructions,
        )
        decimal_pred = max(0.01, min(0.99, binary_prediction.prediction_in_decimal))

        logger.info(
            f"Forecasted URL {question.page_url} with prediction: {decimal_pred}."
        )
        return ReasonedPrediction(prediction_value=decimal_pred, reasoning=reasoning)

    ##################################### MULTIPLE CHOICE QUESTIONS #####################################

    async def _run_forecast_on_multiple_choice(
        self, question: MultipleChoiceQuestion, research: str
    ) -> ReasonedPrediction[PredictedOptionList]:
        prompt = clean_indents(
            f"""
            You are a professional forecaster interviewing for a job.

            Your interview question is:
            {question.question_text}

            The options are: {question.options}


            Background:
            {question.background_info}

            {question.resolution_criteria}

            {question.fine_print}


            Your research assistant says:
            {research}

            Today is {datetime.now().strftime("%Y-%m-%d")}.

            Before answering you write:
            (a) The time left until the outcome to the question is known.
            (b) The status quo outcome if nothing changed.
            (c) A description of a scenario that results in an unexpected outcome.

            {self._get_conditional_disclaimer_if_necessary(question)}
            You write your rationale remembering that (1) good forecasters put extra weight on the status quo outcome since the world changes slowly most of the time, and (2) good forecasters leave some moderate probability on most options to account for unexpected outcomes.

            The last thing you write is your final probabilities for the N options in this order {question.options} as:
            Option_A: Probability_A
            Option_B: Probability_B
            ...
            Option_N: Probability_N
            """
        )
        return await self._multiple_choice_prompt_to_forecast(question, prompt)

    async def _multiple_choice_prompt_to_forecast(
        self,
        question: MultipleChoiceQuestion,
        prompt: str,
    ) -> ReasonedPrediction[PredictedOptionList]:
        parsing_instructions = clean_indents(
            f"""
            Make sure that all option names are one of the following:
            {question.options}

            The text you are parsing may prepend these options with some variation of "Option" which you should remove if not part of the option names I just gave you.
            Additionally, you may sometimes need to parse a 0% probability. Please do not skip options with 0% but rather make it an entry in your final list with 0% probability.
            {self._create_resolved_question_parsing_message()}
            """
        )
        tahminci = self._siradaki_tahminci()
        reasoning = await tahminci.invoke(prompt)
        logger.info(
            f"Reasoning ({tahminci.model}) for URL {question.page_url}: {reasoning}"
        )
        predicted_option_list: PredictedOptionList = await structure_output(
            text_to_structure=reasoning,
            output_type=PredictedOptionList,
            model=self.get_llm("parser", "llm"),
            num_validation_samples=self._structure_output_validation_samples,
            additional_instructions=parsing_instructions,
        )

        logger.info(
            f"Forecasted URL {question.page_url} with prediction: {predicted_option_list}."
        )
        return ReasonedPrediction(
            prediction_value=predicted_option_list, reasoning=reasoning
        )

    ##################################### NUMERIC QUESTIONS #####################################

    async def _run_forecast_on_numeric(
        self, question: NumericQuestion, research: str
    ) -> ReasonedPrediction[NumericDistribution]:
        upper_bound_message, lower_bound_message = (
            self._create_upper_and_lower_bound_messages(question)
        )
        prompt = clean_indents(
            f"""
            You are a professional forecaster interviewing for a job.

            Your interview question is:
            {question.question_text}

            Background:
            {question.background_info}

            {question.resolution_criteria}

            {question.fine_print}

            Units for answer: {question.unit_of_measure if question.unit_of_measure else "Not stated (please infer this)"}

            Your research assistant says:
            {research}

            Today is {datetime.now().strftime("%Y-%m-%d")}.

            {lower_bound_message}
            {upper_bound_message}

            Formatting Instructions:
            - Please notice the units requested and give your answer in these units (e.g. whether you represent a number as 1,000,000 or 1 million).
            - Never use scientific notation.
            - Always start with a smaller number (more negative if negative) and then increase from there. The value for percentile 10 should always be less than the value for percentile 20, and so on.

            Before answering you write:
            (a) The time left until the outcome to the question is known.
            (b) The outcome if nothing changed.
            (c) The outcome if the current trend continued.
            (d) The expectations of experts and markets.
            (e) A brief description of an unexpected scenario that results in a low outcome.
            (f) A brief description of an unexpected scenario that results in a high outcome.

            {self._get_conditional_disclaimer_if_necessary(question)}
            You remind yourself that good forecasters are humble and set wide 90/10 confidence intervals to account for unknown unknowns.

            The last thing you write is your final answer as:
            "
            Percentile 10: XX (lowest number value)
            Percentile 20: XX
            Percentile 40: XX
            Percentile 60: XX
            Percentile 80: XX
            Percentile 90: XX (highest number value)
            "
            """
        )
        return await self._numeric_prompt_to_forecast(question, prompt)

    async def _numeric_prompt_to_forecast(
        self,
        question: NumericQuestion,
        prompt: str,
    ) -> ReasonedPrediction[NumericDistribution]:
        tahminci = self._siradaki_tahminci()
        reasoning = await tahminci.invoke(prompt)
        logger.info(
            f"Reasoning ({tahminci.model}) for URL {question.page_url}: {reasoning}"
        )
        parsing_instructions = clean_indents(
            f"""
            The text given to you is trying to give a forecast distribution for a numeric question.
            - This text is trying to answer the numeric question: "{question.question_text}".
            {self._create_single_distribution_parsing_message(question)}
            {self._create_resolved_question_parsing_message()}
            - When parsing the text, please make sure to give the values (the ones assigned to percentiles) in terms of the correct units.
            - The units for the forecast are: {question.unit_of_measure}
            - Your work will be shown publicly with these units stated verbatim after the numbers your parse.
            - As an example, someone else guessed that the answer will be between {question.lower_bound} {question.unit_of_measure} and {question.upper_bound} {question.unit_of_measure}, so the numbers parsed from an answer like this would be verbatim "{question.lower_bound}" and "{question.upper_bound}".
            - If the answer doesn't give the answer in the correct units, you should parse it in the right units. For instance if the answer gives numbers as $500,000,000 and units are "B $" then you should parse the answer as 0.5 (since $500,000,000 is $0.5 billion).
            - If percentiles are not explicitly given (e.g. only a single value is given) please don't return a parsed output, but rather indicate that the answer is not explicitly given in the text.
            - Turn any values that are in scientific notation into regular numbers.
            """
        )
        percentile_list: list[Percentile] = await structure_output(
            reasoning,
            list[Percentile],
            model=self.get_llm("parser", "llm"),
            additional_instructions=parsing_instructions,
            num_validation_samples=self._structure_output_validation_samples,
        )
        prediction = NumericDistribution.from_question(percentile_list, question)
        logger.info(
            f"Forecasted URL {question.page_url} with prediction: {prediction.declared_percentiles}."
        )
        return ReasonedPrediction(prediction_value=prediction, reasoning=reasoning)

    ##################################### DATE QUESTIONS #####################################

    async def _run_forecast_on_date(
        self, question: DateQuestion, research: str
    ) -> ReasonedPrediction[NumericDistribution]:
        upper_bound_message, lower_bound_message = (
            self._create_upper_and_lower_bound_messages(question)
        )
        prompt = clean_indents(
            f"""
            You are a professional forecaster interviewing for a job.

            Your interview question is:
            {question.question_text}

            Background:
            {question.background_info}

            {question.resolution_criteria}

            {question.fine_print}

            Your research assistant says:
            {research}

            Today is {datetime.now().strftime("%Y-%m-%d")}.

            {lower_bound_message}
            {upper_bound_message}

            Formatting Instructions:
            - This is a date question, and as such, the answer must be expressed in terms of dates.
            - The dates must be written in the format of YYYY-MM-DD. If hours matter, please append the date with the hour in UTC and military time: YYYY-MM-DDTHH:MM:SSZ. No other formatting is allowed.
            - Always start with a lower date chronologically and then increase from there.
            - Do NOT forget this. The dates must be written in chronological order starting at the earliest time at percentile 10 and increasing from there.

            Before answering you write:
            (a) The time left until the outcome to the question is known.
            (b) The outcome if nothing changed.
            (c) The outcome if the current trend continued.
            (d) The expectations of experts and markets.
            (e) A brief description of an unexpected scenario that results in a low outcome.
            (f) A brief description of an unexpected scenario that results in a high outcome.

            {self._get_conditional_disclaimer_if_necessary(question)}
            You remind yourself that good forecasters are humble and set wide 90/10 confidence intervals to account for unknown unknowns.

            The last thing you write is your final answer as:
            "
            Percentile 10: YYYY-MM-DD (oldest date)
            Percentile 20: YYYY-MM-DD
            Percentile 40: YYYY-MM-DD
            Percentile 60: YYYY-MM-DD
            Percentile 80: YYYY-MM-DD
            Percentile 90: YYYY-MM-DD (newest date)
            "
            """
        )
        forecast = await self._date_prompt_to_forecast(question, prompt)
        return forecast

    async def _date_prompt_to_forecast(
        self,
        question: DateQuestion,
        prompt: str,
    ) -> ReasonedPrediction[NumericDistribution]:
        tahminci = self._siradaki_tahminci()
        reasoning = await tahminci.invoke(prompt)
        logger.info(
            f"Reasoning ({tahminci.model}) for URL {question.page_url}: {reasoning}"
        )
        parsing_instructions = clean_indents(
            f"""
            The text given to you is trying to give a forecast distribution for a date question.
            - This text is trying to answer the question: "{question.question_text}".
            {self._create_single_distribution_parsing_message(question)}
            {self._create_resolved_question_parsing_message()}
            - As an example, someone else guessed that the answer will be between {question.lower_bound} and {question.upper_bound}, so the numbers parsed from an answer like this would be verbatim "{question.lower_bound}" and "{question.upper_bound}".
            - The output is given as dates/times please format it into a valid datetime parsable string. Assume midnight UTC if no hour is given.
            - If percentiles are not explicitly given (e.g. only a single value is given) please don't return a parsed output, but rather indicate that the answer is not explicitly given in the text.
            """
        )
        date_percentile_list: list[DatePercentile] = await structure_output(
            reasoning,
            list[DatePercentile],
            model=self.get_llm("parser", "llm"),
            additional_instructions=parsing_instructions,
            num_validation_samples=self._structure_output_validation_samples,
        )

        percentile_list = [
            Percentile(
                percentile=percentile.percentile,
                value=percentile.value.timestamp(),
            )
            for percentile in date_percentile_list
        ]
        prediction = NumericDistribution.from_question(percentile_list, question)
        logger.info(
            f"Forecasted URL {question.page_url} with prediction: {prediction.declared_percentiles}."
        )
        return ReasonedPrediction(prediction_value=prediction, reasoning=reasoning)

    def _create_resolved_question_parsing_message(self) -> str:
        return "- If the text concludes that the question has already resolved *in the past* (i.e. it treats the question as decided rather than something to forecast), please DO NOT return a parsed output, even if a final forecast is also given. Instead indicate that the answer is not explicitly given in the text.\n"

    def _create_single_distribution_parsing_message(
        self, question: NumericQuestion | DateQuestion
    ) -> str:
        message = (
            "- The text may contain multiple percentile distributions (e.g. forecasts for several related questions/entities, or intermediate drafts before a final answer). You must return exactly ONE distribution: the single final distribution that answers the question stated above.\n"
            "- Never merge or concatenate percentile lists that refer to different entities, options, or scenarios. Each percentile should appear at most once in your output.\n"
            "- If there are multiple final distributions and you cannot tell which one answers the question stated above, do not guess or combine them. Instead indicate that the answer is not explicitly given in the text."
        )
        if question.group_question_option is not None:
            message += (
                f'\n- This question is specifically about "{question.group_question_option}" (one subquestion within a group of related questions). '
                f'If the text gives distributions for multiple subjects, return only the distribution for "{question.group_question_option}".'
            )
        return message

    def _create_upper_and_lower_bound_messages(
        self, question: NumericQuestion | DateQuestion
    ) -> tuple[str, str]:
        if isinstance(question, NumericQuestion):
            if question.nominal_upper_bound is not None:
                upper_bound_number = question.nominal_upper_bound
            else:
                upper_bound_number = question.upper_bound
            if question.nominal_lower_bound is not None:
                lower_bound_number = question.nominal_lower_bound
            else:
                lower_bound_number = question.lower_bound
            unit_of_measure = question.unit_of_measure
        elif isinstance(question, DateQuestion):
            upper_bound_number = question.upper_bound.date().isoformat()
            lower_bound_number = question.lower_bound.date().isoformat()
            unit_of_measure = ""
        else:
            raise ValueError()

        if question.open_upper_bound:
            upper_bound_message = f"The question creator thinks the number is likely not higher than {upper_bound_number} {unit_of_measure}."
        else:
            upper_bound_message = f"The outcome can not be higher than {upper_bound_number} {unit_of_measure}."

        if question.open_lower_bound:
            lower_bound_message = f"The question creator thinks the number is likely not lower than {lower_bound_number} {unit_of_measure}."
        else:
            lower_bound_message = f"The outcome can not be lower than {lower_bound_number} {unit_of_measure}."
        return upper_bound_message, lower_bound_message

    ##################################### CONDITIONAL QUESTIONS #####################################

    async def _run_forecast_on_conditional(
        self, question: ConditionalQuestion, research: str
    ) -> ReasonedPrediction[ConditionalPrediction]:
        parent_info, full_research = await self._get_question_prediction_info(
            question.parent, research, "parent"
        )
        child_info, full_research = await self._get_question_prediction_info(
            question.child, research, "child"
        )
        yes_info, full_research = await self._get_question_prediction_info(
            question.question_yes, full_research, "yes"
        )
        no_info, full_research = await self._get_question_prediction_info(
            question.question_no, full_research, "no"
        )
        full_reasoning = clean_indents(
            f"""
            ## Parent Question Reasoning
            {parent_info.reasoning}
            ## Child Question Reasoning
            {child_info.reasoning}
            ## Yes Question Reasoning
            {yes_info.reasoning}
            ## No Question Reasoning
            {no_info.reasoning}
        """
        )
        full_prediction = ConditionalPrediction(
            parent=parent_info.prediction_value,  # type: ignore
            child=child_info.prediction_value,  # type: ignore
            prediction_yes=yes_info.prediction_value,  # type: ignore
            prediction_no=no_info.prediction_value,  # type: ignore
        )
        return ReasonedPrediction(
            reasoning=full_reasoning, prediction_value=full_prediction
        )

    async def _get_question_prediction_info(
        self, question: MetaculusQuestion, research: str, question_type: str
    ) -> tuple[ReasonedPrediction[PredictionTypes | PredictionAffirmed], str]:
        from forecasting_tools.data_models.data_organizer import DataOrganizer

        previous_forecasts = question.previous_forecasts
        if (
            question_type in ["parent", "child"]
            and previous_forecasts
            and question_type not in self.force_reforecast_in_conditional
        ):
            # TODO: add option to not affirm current parent/child forecasts, create new forecast
            previous_forecast = previous_forecasts[-1]
            current_utc_time = datetime.now(timezone.utc)
            if (
                previous_forecast.timestamp_end is None
                or previous_forecast.timestamp_end > current_utc_time
            ):
                pretty_value = DataOrganizer.get_readable_prediction(previous_forecast)  # type: ignore
                prediction = ReasonedPrediction(
                    prediction_value=PredictionAffirmed(),
                    reasoning=f"Already existing forecast reaffirmed at {pretty_value}.",
                )
                return (prediction, research)  # type: ignore
        info = await self._make_prediction(question, research)
        full_research = self._add_reasoning_to_research(research, info, question_type)
        return info, full_research  # type: ignore

    def _add_reasoning_to_research(
        self,
        research: str,
        reasoning: ReasonedPrediction[PredictionTypes],
        question_type: str,
    ) -> str:
        from forecasting_tools.data_models.data_organizer import DataOrganizer

        question_type = question_type.title()
        return clean_indents(
            f"""
            {research}
            ---
            ## {question_type} Question Information
            You have previously forecasted the {question_type} Question to the value: {DataOrganizer.get_readable_prediction(reasoning.prediction_value)}
            This is relevant information for your current forecast, but it is NOT your current forecast, but previous forecasting information that is relevant to your current forecast.
            The reasoning for the {question_type} Question was as such:
            ```
            {reasoning.reasoning}
            ```
            This is absolutely essential: do NOT use this reasoning to re-forecast the {question_type} question.
            """
        )

    def _get_conditional_disclaimer_if_necessary(
        self, question: MetaculusQuestion
    ) -> str:
        if question.conditional_type not in ["yes", "no"]:
            return ""
        return clean_indents(
            """
            As you are given a conditional question with a parent and child, you are to only forecast the **CHILD** question, given the parent question's resolution.
            You never re-forecast the parent question under any circumstances, but you use probabilistic reasoning, strongly considering the parent question's resolution, to forecast the child question.
            """
        )


if __name__ == "__main__":
    # Windows konsolunda emoji gibi karakterler yüzünden çökmeyi önler.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(errors="replace")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    parser = argparse.ArgumentParser(description="Metaculus FutureEval tahmin botu")
    parser.add_argument(
        "--mode",
        type=str,
        choices=["tournament", "minibench", "metaculus_cup", "test_questions"],
        default="tournament",
        help="Neye tahmin yapılacak (varsayılan: tournament = ana turnuva + MiniBench)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Deneme: tahminleri Metaculus'a GÖNDERMEZ, raporları raporlar/ "
            "klasörüne kaydeder. Yalnızca --mode test_questions ile."
        ),
    )
    parser.add_argument(
        "--max-questions",
        type=int,
        default=None,
        help="En fazla kaç test sorusu (yalnızca --mode test_questions ile; ucuz deneme için).",
    )
    args = parser.parse_args()
    run_mode: Literal["tournament", "minibench", "metaculus_cup", "test_questions"] = (
        args.mode
    )
    if args.max_questions is not None and run_mode != "test_questions":
        print("--max-questions yalnızca --mode test_questions ile kullanılabilir.")
        sys.exit(1)

    # Metaculus kuralı: canlı bot turnuvasının açık soruları önceden incelenip
    # bot onlara göre ayarlanamaz. Bu yüzden deneme modu yalnızca test sorularında.
    if args.dry_run and run_mode != "test_questions":
        print("Deneme modu (--dry-run) yalnızca --mode test_questions ile kullanılabilir.")
        print(
            "Metaculus kuralı: canlı turnuva soruları önceden incelenip bot onlara göre ayarlanamaz."
        )
        sys.exit(1)
    if MODEL_PROFILI not in MODEL_PROFILLERI:
        print(
            f"Bilinmeyen BOT_MODEL_PROFILI: '{MODEL_PROFILI}'. "
            f"Seçenekler: {', '.join(MODEL_PROFILLERI)}"
        )
        sys.exit(1)
    if TAHMIN_SAYISI < 1:
        print("BOT_TAHMIN_SAYISI en az 1 olmalı.")
        sys.exit(1)

    check_environment(strict=True)
    publish_to_metaculus = not args.dry_run
    reports_folder = "raporlar" if args.dry_run else None
    if reports_folder:
        os.makedirs(reports_folder, exist_ok=True)
    print_startup_banner(run_mode, will_publish=publish_to_metaculus)
    if _is_real_env("OPENROUTER_API_KEY"):
        model_1, model_2 = MODEL_PROFILLERI[MODEL_PROFILI]
        print(
            f"Profil: {MODEL_PROFILI} | Tahminciler: {model_1} + {model_2} | "
            f"Soru başına {TAHMIN_SAYISI} tahmin"
        )
        print(f"Araştırma: {TahminBotu._arastirma_kaynaklari_aciklamasi()}\n")
    else:
        print(
            "UYARI: OPENROUTER_API_KEY yok; kütüphanenin eski varsayılan modelleri kullanılacak.\n"
        )

    # Modeller TahminBotu._llm_config_defaults içinde ayarlanır (yukarıdaki BOT AYARLARI).
    template_bot = TahminBotu(
        research_reports_per_question=1,
        predictions_per_research_report=TAHMIN_SAYISI,
        use_research_summary_to_forecast=False,
        publish_reports_to_metaculus=publish_to_metaculus,
        folder_to_save_reports_to=reports_folder,
        skip_previously_forecasted_questions=True,
        extra_metadata_in_explanation=True,
    )

    # Per-mode tournament URL shown in the summary banner footer. These
    # piggyback on the forecasting_tools SDK constants and need updating
    # whenever those rotate seasons.
    TOURNAMENT_URLS = {
        "tournament": "https://www.metaculus.com/tournament/fall-futureeval-2026/",
        "minibench": "https://www.metaculus.com/tournament/minibench/",
        "metaculus_cup": "https://www.metaculus.com/tournament/metaculus-cup-fall-2026/",
        "test_questions": "https://www.metaculus.com/tournament/bot-testing-area/",
    }

    # Dispatch on mode. Each branch produces a list of ForecastReport (or
    # exceptions, since return_exceptions=True) which then flows into the
    # summary printers below.
    client = MetaculusClient()
    if run_mode == "tournament":
        seasonal_tournament_reports = asyncio.run(
            template_bot.forecast_on_tournament(
                client.CURRENT_AI_COMPETITION_ID, return_exceptions=True
            )
        )
        minibench_reports = asyncio.run(
            template_bot.forecast_on_tournament(
                client.CURRENT_MINIBENCH_ID, return_exceptions=True
            )
        )
        forecast_reports = seasonal_tournament_reports + minibench_reports
    elif run_mode == "minibench":
        # Yalnızca MiniBench (iki haftalık turlar, tur başına ~60 soru):
        # düşük bütçeyle başlamak için.
        forecast_reports = asyncio.run(
            template_bot.forecast_on_tournament(
                client.CURRENT_MINIBENCH_ID, return_exceptions=True
            )
        )
    elif run_mode == "metaculus_cup":
        # The Metaculus Cup may be uninitialized near the start of a season
        # (Jan/May/Sep). MetaculusClient.ACX_2025_TOURNAMENT = 32564 and
        # MetaculusClient.AI_2027_TOURNAMENT_ID = "ai-2027" are also valid
        # targets here.
        template_bot.skip_previously_forecasted_questions = False
        forecast_reports = asyncio.run(
            template_bot.forecast_on_tournament(
                client.CURRENT_METACULUS_CUP_ID, return_exceptions=True
            )
        )
    elif run_mode == "test_questions":
        # The bot-testing-area tournament contains all question types and is
        # the recommended target for smoke-testing your bot.
        # https://www.metaculus.com/tournament/bot-testing-area/
        template_bot.skip_previously_forecasted_questions = False
        test_sorulari = client.get_all_open_questions_from_tournament(
            "bot-testing-area"
        )
        if args.max_questions:
            # Ucuz deneme için soru sayısını sınırla.
            test_sorulari = test_sorulari[: args.max_questions]
        print(f"Test sorusu sayısı: {len(test_sorulari)}\n")
        forecast_reports = asyncio.run(
            template_bot.forecast_questions(test_sorulari, return_exceptions=True)
        )

    template_bot.log_report_summary(forecast_reports)
    print_run_summary_banner(
        forecast_reports,
        will_publish=publish_to_metaculus,
        tournament_url=TOURNAMENT_URLS.get(run_mode),
    )
