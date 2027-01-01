# Dataset quality check — Dataset_v14.xlsx

- Sheet1 data rows: **625**
- Blank cells in the 10 main columns: **0**
- Sheets: Sheet1, Review, Possible_duplicates, New_idioms_index

## Exact duplicate values in one column

- **English**: 15 repeated value(s)
  - rows [21, 286]: To blow one's own trumpet
  - rows [23, 272]: To call a spade a spade
  - rows [46, 561]: To shout from the rooftops
  - rows [53, 457]: A wolf in sheep's clothing
  - rows [164, 325]: To go cap in hand
  - rows [267, 432]: A bitter pill to swallow
  - rows [268, 320]: To pull a fast one
  - rows [289, 466, 571]: To drag someone's name through the mud
  - rows [297, 606]: To break the ice
  - rows [305, 579]: To let the cat out of the bag
  - rows [395, 541]: To throw a wrench in the works
  - rows [399, 554]: To put one's life on the line
  - rows [400, 514]: To ask for trouble
  - rows [415, 622]: Every cloud has a silver lining
  - rows [483, 540]: All bark and no bite
- **Literal translation**: 2 repeated value(s)
  - rows [117, 359]: To turn the face away
  - rows [184, 188]: To break the heart
- **English meaning**: 2 repeated value(s)
  - rows [179, 511]: to become extremely angry
  - rows [219, 247]: to start something that will grow later
- **Persian meaning**: 1 repeated value(s)
  - rows [179, 511]: به شدت عصبانی شدن

## Duplicate normalized English idioms

- rows [21, 286]
- rows [23, 272]
- rows [46, 561]
- rows [53, 457]
- rows [164, 325]
- rows [267, 432]
- rows [268, 320]
- rows [289, 466, 571]
- rows [297, 606]
- rows [305, 579]
- rows [395, 541]
- rows [399, 554]
- rows [400, 514]
- rows [415, 622]
- rows [483, 540]

## Sheet `Possible_duplicates`: 0 row(s)

Possible duplicate pairs listed by the authors (row A / row B):

## Sheet `Review`: 40 row(s)

Open review notes listed by the authors (row, language, issue, suggested fix):
- row 5 (Persian, concept_004): Not a recognised idiom -> suggested: کوه کندن
- row 23 (English, concept_022): “Call a spade a spade” means speak plainly, not separate truth from falsehood -> suggested: To separate fact from fiction
- row 46 (Persian, concept_045): Past-tense sentence, not the infinitive form -> suggested: بر سر زبان‌ها انداختن
- row 50 (English, concept_049): Meaning is to undo effort, not ruin a person -> suggested: To undo all the good work
- row 60 (Persian, concept_059): Explanatory note inside the idiom cell -> suggested: آزمون آتش
- row 68 (Persian, concept_067): Past-tense form -> suggested: نفس راحتی کشیدن
- row 72 (Persian, concept_071): Means to threaten, not to dominate -> suggested: حرف اول را زدن
- row 87 (Persian, concept_087): Wrong concept: these are “iron cuts iron” sayings (see row 85) -> suggested: مثل باد رفتن
- row 89 (English, concept_089): Hindi means give and take; English means easy come, easy go -> suggested: Give and take
- row 89 (Persian, concept_089): Same mismatch as the English -> suggested: از هر دست بدهی از همان دست می‌گیری
- row 141 (Persian, concept_142): Means to take a plunge, not to brace for a blow -> suggested: دل قوی داشتن
- row 156 (Persian, concept_157): Means to feel pity -> suggested: دل‌خون بودن
- row 166 (Persian, concept_167): Means “in an instant” -> suggested: با نگاه حرف زدن
- row 175 (Persian, concept_176): Does not mean restraining a desire -> suggested: پا روی دل خود گذاشتن
- row 177 (English, concept_178): Hindi means to panic, not to be exhausted -> suggested: To go to pieces
- row 177 (Persian, concept_178): Should express panic -> suggested: دست و پای خود را گم کردن
- row 180 (English, concept_181): “Catch one’s breath” means to rest -> suggested: To have one’s heart in one’s mouth
- row 181 (Persian, concept_182): Means “was destined to survive”: the opposite -> suggested: نفس‌های آخر را کشیدن
- row 245 (Persian, concept_247): Means “you get what you pay for” -> suggested: دسترنج خود را دیدن
- row 262 (Persian, concept_264): Means to be childless -> suggested: اجاق خاموش بودن
- row 265 (Persian, concept_267): Slang for being in prison -> suggested: جان کندن
- row 284 (Persian, concept_286): Praises concise speech, not silence -> suggested: اگر گفتن نقره است، خاموشی طلاست
- row 296 (Persian, concept_298): Means playing cat and mouse -> suggested: بهانه تراشیدن
- row 304 (Persian, concept_306): Means to speak fluently -> suggested: مُقُر آمدن
- row 322 (Hindi, concept_324): Words missing from the idiom -> suggested: नाम पर बट्टा लगना
- row 340 (Persian, concept_343): Means “to be quits” -> suggested: حساب‌پاک بودن
- row 354 (Hindi, concept_357): Ungrammatical -> suggested: दोस्ती निभाना
- row 355 (Hindi, concept_358): Typo: दुश्मी -> suggested: दुश्मनी मोल लेना
- row 382 (Persian, concept_387): Opposite meaning: it says to sour relations between two people -> suggested: همه را با خود همراه کردن
- row 386 (Hindi, concept_391): Usual form is different -> suggested: बुढ़ापे की लाठी
- row 437 (Persian, concept_444): Means keeping up with the Joneses -> suggested: ترس از حرف مردم
- row 454 (Persian, concept_462): Second saying is unrelated to the concept -> suggested: Delete “خر ما از کرّگی دم نداشت”
- row 461 (Persian, concept_469): “Elephant and teacup” is about a size mismatch -> suggested: ریسمان را مار پنداشتن
- row 467 (Persian, concept_475): Means to give up writing -> suggested: شاهکار آفریدن
- row 491 (English, concept_499): Hindi means to give someone a rough time -> suggested: To give someone a rough time
- row 497 (English, concept_505): Hindi means to discard someone -> suggested: To cast someone aside
- row 510 (English, concept_523): “I miss you” is not the meaning of the Hindi -> suggested: To wait until one’s eyes grow weary
- row 510 (Persian, concept_523): Should express long waiting -> suggested: چشم به در خشک شدن
- row 514 (Persian, concept_530): Not a recognised idiom -> suggested: با دم شیر بازی کردن
- row 532 (Persian, concept_560): Garbled saying -> suggested: آب که از سر گذشت، چه یک وجب چه صد وجب

## Review fixes status

- Review notes whose suggested text matches Sheet1: **11**
- Review notes still open (suggested text not in Sheet1): **29**
