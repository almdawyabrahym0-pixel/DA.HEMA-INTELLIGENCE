export type MarketingCopy = {
  nav: { platform: string; industries: string; technology: string; docs: string; signIn: string };
  hero: { eyebrow: string; title: string; body: string; primary: string; secondary: string; note: string };
  problem: { eyebrow: string; title: string; body: string; points: { title: string; body: string }[] };
  platform: { eyebrow: string; title: string; body: string; engines: { name: string; body: string }[] };
  industries: { eyebrow: string; title: string; body: string; items: string[] };
  trust: { eyebrow: string; title: string; body: string; points: { title: string; body: string }[] };
  cta: { title: string; body: string; action: string };
  footer: { note: string; docs: string };
};

export const marketing: Record<"en" | "ar", MarketingCopy> = {
  en: {
    nav: { platform: "Platform", industries: "Industries", technology: "Technology", docs: "Documentation", signIn: "Sign in" },
    hero: {
      eyebrow: "Decision Intelligence Operating System",
      title: "Turn business data into smarter decisions.",
      body: "DA.HEMA Intelligence sits above the systems you already run. It reads your operational data, forecasts what is coming, computes the best feasible action under your real constraints, and puts that decision in front of a named person to approve.",
      primary: "Sign in to the platform",
      secondary: "Read the architecture",
      note: "Zero-budget, open source, runs locally. No paid API, no external model endpoint.",
    },
    problem: {
      eyebrow: "The problem we solve",
      title: "Most operational decisions still run on intuition and spreadsheets.",
      body: "Serious optimisation usually means months of modelling and specialists who leave with the model. The daily decisions - what to produce, what to reorder, which order to expedite - keep being made without the arithmetic.",
      points: [
        { title: "The data exists, the decision does not", body: "Sales, stock, purchasing and production live in separate systems. Nobody joins them at the moment a decision is needed." },
        { title: "Models nobody can audit", body: "A forecast with no measured error and an optimiser with no solver status is a guess wearing a suit." },
        { title: "Approvals with no trail", body: "When a recommendation is accepted, the reasoning, the assumptions and the approver usually vanish." },
      ],
    },
    platform: {
      eyebrow: "The platform",
      title: "One engine per question, one decision record for all of them.",
      body: "Every capability returns its evidence: the data it used, the objective, the constraints, the alternatives, the model version and the measured result.",
      engines: [
        { name: "Analytics", body: "KPIs with published formulas, period comparison, drill-down to the transaction behind the number." },
        { name: "Forecasting", body: "Demand models scored on a holdout window against a naive baseline, with prediction intervals." },
        { name: "Optimisation", body: "Linear, mixed-integer and constraint models that report feasibility, solver status and objective value." },
        { name: "Decisions", body: "Recommendations with problem, data, objective, constraints, assumptions, alternatives and expected impact." },
      ],
    },
    industries: {
      eyebrow: "Industry packs",
      title: "The same engine, configured for how your operation actually works.",
      body: "Each pack defines its own master data, constraints and decision templates instead of pretending every business is the same.",
      items: ["Manufacturing", "Retail", "E-commerce", "Logistics", "Healthcare", "Food and beverage", "Wholesale", "Services"],
    },
    trust: {
      eyebrow: "How we build",
      title: "Nothing here is claimed before it runs.",
      body: "This is an early product and it says so. The foundation is tested; the business modules are not built yet. What exists is verified, and what does not exist is listed as missing.",
      points: [
        { title: "Tenant isolation in the database", body: "Every tenant-owned row carries its organisation, enforced on the server and covered by tests that attempt cross-tenant reads." },
        { title: "Append-only audit trail", body: "Sign-ins, changes and refused actions are recorded, and the records refuse to be updated or deleted." },
        { title: "Human approval on consequential actions", body: "The system recommends. A named person approves, and the approval is part of the record." },
      ],
    },
    cta: { title: "See what is actually built.", body: "The platform is running locally with a tested API. Sign in, or read the documentation before you trust a single number.", action: "Sign in" },
    footer: { note: "Open source, zero budget, local first.", docs: "API documentation" },
  },
  ar: {
    nav: { platform: "المنصة", industries: "القطاعات", technology: "التقنية", docs: "التوثيق", signIn: "تسجيل الدخول" },
    hero: {
      eyebrow: "نظام تشغيل ذكاء القرار",
      title: "حوّل بيانات العمل إلى قرارات أذكى.",
      body: "DA.HEMA Intelligence يعمل فوق الأنظمة التي تستخدمها بالفعل. يقرأ بيانات التشغيل، يتوقع القادم، يحسب أفضل قرار ممكن داخل قيودك الحقيقية، ثم يعرضه على شخص محدد ليُعتمده.",
      primary: "تسجيل الدخول",
      secondary: "قراءة التصميم",
      note: "بدون ميزانية، مفتوح المصدر، يعمل محليًا. لا واجهات مدفوعة ولا نماذج خارجية.",
    },
    problem: {
      eyebrow: "المشكلة التي نحلها",
      title: "معظم قرارات التشغيل ما زالت تُتخذ بالحدس وجداول البيانات.",
      body: "التحسين الجاد يعني عادة شهورًا من النمذجة ومتخصصين يرحلون ومعهم النموذج. أما القرارات اليومية - ماذا ننتج، ماذا نطلب، أي طلبية نُسرّع - فتُتخذ بلا حساب.",
      points: [
        { title: "البيانات موجودة والقرار غائب", body: "المبيعات والمخزون والمشتريات والإنتاج في أنظمة منفصلة، ولا أحد يربطها في لحظة القرار." },
        { title: "نماذج لا يمكن تدقيقها", body: "توقع بلا خطأ مقاس، ومُحسِّن بلا حالة محلل، هو تخمين في ثوب رسمي." },
        { title: "اعتمادات بلا أثر", body: "حين يُعتمد قرار، يضيع سببه وافتراضاته واسم من اعتمده." },
      ],
    },
    platform: {
      eyebrow: "المنصة",
      title: "محرك لكل سؤال، وسجل قرار واحد يجمعها.",
      body: "كل قدرة تُرجع دليلها: البيانات التي استخدمتها، الهدف، القيود، البدائل، إصدار النموذج، والنتيجة المقاسة.",
      engines: [
        { name: "التحليلات", body: "مؤشرات بمعادلات منشورة، مقارنة فترات، وتفصيل حتى الحركة التي أنتجت الرقم." },
        { name: "التوقعات", body: "نماذج طلب تُقاس على فترة اختبار مقابل خط أساس بسيط، مع فترات ثقة." },
        { name: "التحسين", body: "نماذج خطية ومختلطة وقيود تُرجع الجدوى وحالة المحلل وقيمة الهدف." },
        { name: "القرارات", body: "توصيات بالمشكلة والبيانات والهدف والقيود والافتراضات والبدائل والأثر المتوقع." },
      ],
    },
    industries: {
      eyebrow: "حزم القطاعات",
      title: "نفس المحرك، مُهيأ لطريقة عمل تشغيلك.",
      body: "كل حزمة تعرّف بياناتها وقيودها وقوالب قرارها، بدلًا من معاملة كل عمل كأنه نسخة من الآخر.",
      items: ["التصنيع", "التجزئة", "التجارة الإلكترونية", "اللوجستيات", "الرعاية الصحية", "الأغذية والمشروبات", "الجملة", "الخدمات"],
    },
    trust: {
      eyebrow: "كيف نبني",
      title: "لا شيء يُقال قبل أن يُشغَّل.",
      body: "هذا منتج في بدايته ويقول ذلك. الأساس مُختبَر، ووحدات العمل لم تُبنَ بعد. ما يوجد مُتحقَّق منه، وما لا يوجد مذكور كغائب.",
      points: [
        { title: "عزل المستأجرين في قاعدة البيانات", body: "كل صف يخص مؤسسة يحمل معرّفها، مفروضًا على السيرفر ومغطى باختبارات تحاول القراءة عبر المستأجرين." },
        { title: "سجل تدقيق لا يُعدَّل", body: "الدخول والتغييرات والمحاولات المرفوضة تُسجَّل، والسجلات ترفض التعديل والحذف." },
        { title: "اعتماد بشري للقرارات المؤثرة", body: "النظام يوصي، وشخص محدد يعتمد، والاعتماد جزء من السجل." },
      ],
    },
    cta: { title: "شاهد ما هو مبني فعلًا.", body: "المنصة تعمل محليًا بواجهة مُختبَرة. سجّل الدخول، أو اقرأ التوثيق قبل أن تثق في أي رقم.", action: "تسجيل الدخول" },
    footer: { note: "مفتوح المصدر، بلا ميزانية، يعمل محليًا.", docs: "توثيق الواجهة" },
  },
};
