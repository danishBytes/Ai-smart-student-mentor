"use client";
import type { MentorDataProcessing } from '@/lib/student-api';

// Plain-language notice of where Mentor questions go, built from the server's own description of the
// configured AI provider (GET /mentor/status → data_processing), so it can never drift from the deployment.
const text = {
  en: {
    title: 'How your questions are answered',
    local: 'Answers come from an AI model running on this institution’s own server. Your messages are not sent to an outside AI company.',
    cloud: (names: string) => `To answer, Trialshopy sends your question to ${names}, an outside AI service.`,
    trains: 'On this free service, the provider may use what is sent to improve its products, and its staff may read it.',
    noTrain: 'The provider states that it does not use what is sent to train its AI models.',
    sentTitle: 'What is sent and what is not',
    sent: 'Sent: your question, the recent messages in this conversation, and a summary of your Trialshopy record (learner category, class or year, subjects and interests, target career, skill levels, assessment scores and roadmap). Marks and attendance are included only if you allowed academic records in your profile.',
    notSent: 'Not sent: your name, email, phone number, uploaded documents, or the free-text goal and bio in your profile.',
    advice: 'Do not type passwords, phone numbers, addresses, health details or anything about other people. If you prefer not to use an outside AI service, do not use the Mentor; the rest of Trialshopy works without it.',
    terms: 'Provider terms', policy: 'Privacy policy',
  },
  hi: {
    title: 'आपके प्रश्नों का उत्तर कैसे दिया जाता है',
    local: 'उत्तर इस संस्थान के अपने सर्वर पर चलने वाले AI मॉडल से आते हैं। आपके संदेश किसी बाहरी AI कंपनी को नहीं भेजे जाते।',
    cloud: (names: string) => `उत्तर देने के लिए Trialshopy आपका प्रश्न ${names} को भेजता है, जो एक बाहरी AI सेवा है।`,
    trains: 'इस मुफ़्त सेवा में प्रदाता भेजी गई जानकारी का उपयोग अपने उत्पाद सुधारने के लिए कर सकता है, और उसके कर्मचारी इसे पढ़ सकते हैं।',
    noTrain: 'प्रदाता के अनुसार वह भेजी गई जानकारी से अपने AI मॉडल प्रशिक्षित नहीं करता।',
    sentTitle: 'क्या भेजा जाता है और क्या नहीं',
    sent: 'भेजा जाता है: आपका प्रश्न, इस बातचीत के हाल के संदेश, और आपके Trialshopy रिकॉर्ड का सारांश (learner श्रेणी, कक्षा या वर्ष, विषय और रुचियाँ, लक्ष्य करियर, skill स्तर, assessment अंक और roadmap)। अंक और उपस्थिति केवल तभी शामिल होते हैं जब आपने प्रोफ़ाइल में शैक्षणिक रिकॉर्ड की अनुमति दी हो।',
    notSent: 'नहीं भेजा जाता: आपका नाम, ईमेल, फ़ोन नंबर, अपलोड किए गए दस्तावेज़, या प्रोफ़ाइल में लिखा आपका लक्ष्य और परिचय।',
    advice: 'पासवर्ड, फ़ोन नंबर, पता, स्वास्थ्य की जानकारी या दूसरे लोगों के बारे में कुछ भी न लिखें। अगर आप बाहरी AI सेवा का उपयोग नहीं करना चाहते, तो Mentor का उपयोग न करें; Trialshopy का बाकी हिस्सा इसके बिना भी काम करता है।',
    terms: 'प्रदाता की शर्तें', policy: 'गोपनीयता नीति',
  },
};

export function AiDataNotice({ info, language, variant = 'banner' }: { info?: MentorDataProcessing; language: 'en' | 'hi'; variant?: 'banner' | 'plain' }) {
  if (!info || info.mode === 'none') return null;
  const t = text[language];
  if (info.mode === 'local') return <p className={variant === 'plain' ? undefined : 'text-xs text-gray-600'} data-ai-processing="local">{t.local}</p>;
  const names = info.processors.map(p => p.name).join(language === 'hi' ? ' और ' : ' and ');
  return <section aria-label={t.title} data-ai-processing="cloud" className={variant === 'plain' ? 'space-y-2' : 'space-y-1 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-slate-800'}>
    <p><strong>{t.title}.</strong> {t.cloud(names)} {info.trains_on_content ? t.trains : t.noTrain}</p>
    <details><summary className="cursor-pointer font-semibold">{t.sentTitle}</summary>
      <p className="mt-1">{t.sent}</p><p className="mt-1">{t.notSent}</p>
      <p className="mt-1">{t.terms}: {info.processors.map((p, i) => <span key={p.terms_url}>{i > 0 && ' · '}<a className="underline" href={p.terms_url} target="_blank" rel="noopener noreferrer">{p.name}</a></span>)} · <a className="underline" href="/privacy" target="_blank" rel="noopener noreferrer">{t.policy}</a></p>
    </details>
    <p>{t.advice}</p>
  </section>;
}
