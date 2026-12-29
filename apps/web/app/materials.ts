import { useEffect, useRef, useState } from "react";
import {
  api,
  ApiError,
  read,
  type Course,
  type Lang,
  type Material,
  type MaterialRef,
} from "./api";
import { fill, type Translator } from "./labels";
import { uploadMiB } from "./upload-limit";
import { languages } from "./languages";

/** The pages to study. Undefined means the whole file. */
export type Range = { first: number; last: number };
/** The file in the home composer. */
export type Attached = { id: string; range?: Range };

export const isReading = (m: Material) =>
  m.status === "queued" || m.status === "processing";
export const isPhoto = (mime: string) => mime.startsWith("image/");
export const lessonsOf = (id: string, courses: Course[]) =>
  courses.filter((course) => course.material?.id === id);
/** The value for the lang attribute of text from the file. */
export const sourceLang = (m?: Material) =>
  !m || m.source_language === "auto" ? undefined : m.source_language;
export const sourceName = (m: Material) =>
  m.source_language in languages
    ? languages[m.source_language as Lang]
    : undefined;

const signedOut = (e: unknown) => e instanceof ApiError && e.status === 401;

/** The learner's files. Files that are still being read are polled until they are ready or failed. */
export function useMaterials(
  owner: string | undefined,
  expired: () => void,
  finished: (m: Material) => void,
) {
  // Null until the first list arrives. That is not the same as an empty library.
  const [list, setList] = useState<Material[] | null>(null);
  const [failed, setFailed] = useState(false);
  const changes = useRef(0);
  const latest = useRef({ owner, expired, finished });
  useEffect(() => {
    latest.current = { owner, expired, finished };
  });
  async function load(): Promise<void> {
    const asked = latest.current.owner;
    const before = changes.current;
    setFailed(false);
    try {
      const { materials } = await api<{ materials: Material[] }>("materials");
      if (asked !== latest.current.owner) return;
      // A file was added or removed while this list was on its way.
      if (before !== changes.current) return load();
      setList(materials);
    } catch (e) {
      if (asked !== latest.current.owner) return;
      if (signedOut(e)) latest.current.expired();
      else setFailed(true);
    }
  }
  /** Adds a file, or replaces the copy we have. The server returns the old record for a repeat upload. */
  function put(m: Material) {
    changes.current++;
    setList((old) =>
      old?.some((x) => x.id === m.id)
        ? old.map((x) => (x.id === m.id ? m : x))
        : [m, ...(old ?? [])],
    );
  }
  useEffect(() => {
    if (owner) void load();
  }, [owner]);
  const waiting = (list ?? [])
    .filter(isReading)
    .map((m) => m.id)
    .join();
  useEffect(() => {
    if (!owner || !waiting) return;
    let stopped = false;
    let timer: number;
    async function check() {
      for (const id of waiting.split(","))
        try {
          const m = await api<Material>("materials/" + id);
          if (stopped) return;
          put(m);
          if (!isReading(m)) latest.current.finished(m);
        } catch (e) {
          if (stopped) return;
          if (signedOut(e)) {
            latest.current.expired();
            return;
          }
          // Removed in another tab. Other errors are temporary, so keep polling.
          if (e instanceof ApiError && e.status === 404) drop(id);
        }
      timer = window.setTimeout(check, 3500);
    }
    timer = window.setTimeout(check, 2500);
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, [owner, waiting]);
  function drop(id: string) {
    changes.current++;
    setList((old) => old && old.filter((m) => m.id !== id));
  }
  return {
    list,
    failed,
    load,
    put,
    drop,
    forget: () => {
      setList(null);
      setFailed(false);
    },
  };
}

/** Sends the file itself as the body. api() sends JSON. */
export async function sendFile(
  file: File,
  language: string,
  writing: string,
  signal: AbortSignal,
) {
  return read<Material>(
    await fetch("/v1/materials", {
      method: "POST",
      body: file,
      signal,
      headers: {
        "x-swadhyay": "1",
        "Content-Type": file.type,
        "x-file-name": encodeURIComponent(shortName(file.name)),
        "x-source-language": language,
        "x-content-type": writing,
      },
    }),
  );
}
/** The server accepts names of up to 180 characters. */
export function shortName(name: string) {
  const letters = [...name];
  if (letters.length <= 180) return name;
  const end = name.slice(name.lastIndexOf("."));
  return letters.slice(0, 180 - end.length).join("") + end;
}

/** The text of one page. A late answer for another page is ignored. */
export function usePageText(id: string, page: number, expired: () => void) {
  const key = id + "/" + page;
  const [got, setGot] = useState<{
    key: string;
    text?: string;
    failed?: boolean;
  }>({ key: "" });
  const [tries, setTries] = useState(0);
  const leave = useRef(expired);
  useEffect(() => {
    leave.current = expired;
  });
  useEffect(() => {
    let late = false;
    api<{ text: string }>(`materials/${id}/pages/${page}`).then(
      ({ text }) => {
        if (!late) setGot({ key, text });
      },
      (e) => {
        if (late) return;
        if (signedOut(e)) leave.current();
        else setGot({ key, failed: true });
      },
    );
    return () => {
      late = true;
    };
  }, [id, page, key, tries]);
  const mine = got.key === key ? got : undefined;
  return {
    text: mine?.text,
    failed: !!mine?.failed,
    retry: () => {
      setGot({ key: "" });
      setTries((n) => n + 1);
    },
  };
}

export const countPages = (t: Translator, n: number) =>
  n === 1
    ? t("1 page", "1 पेज")
    : fill(t("{n} pages", "{n} पेज"), { n });
export const countLessons = (t: Translator, n: number) =>
  n === 1
    ? t("1 lesson", "1 पाठ")
    : fill(t("{n} lessons", "{n} पाठ"), { n });

/** "12 pages", "p. 3" or "pp. 3–5" */
export function rangeWords(
  t: Translator,
  total: number,
  { first, last }: Range = { first: 1, last: total },
) {
  if (first === 1 && last === total) return countPages(t, total);
  return first === last
    ? fill(t("p. {n}", "पेज {n}"), { n: first })
    : fill(t("pp. {first}–{last}", "पेज {first}–{last}"), { first, last });
}
export const refWords = (t: Translator, m: MaterialRef) =>
  rangeWords(t, m.page_count, { first: m.first_page, last: m.last_page });

export const statusWords = (t: Translator, m: Material) =>
  ({
    queued: t(
      "Waiting to be read",
      "पढ़े जाने की प्रतीक्षा",
      "Padhe jaane ka wait",
    ),
    processing: t("Reading…", "पढ़ रहे हैं…", "Padh rahe hain…"),
    ready: t("Ready", "तैयार"),
    failed: t("Could not be read", "पढ़ा नहीं जा सका", "Padha nahi ja saka"),
  })[m.status];

/** material.error as a title and one thing the learner can do. */
export function failure(t: Translator, error: string | null) {
  const known: Record<string, [string, string]> = {
    no_text: [
      t(
        "No readable text found",
        "पढ़ने लायक टेक्स्ट नहीं मिला",
        "Padhne layak text nahi mila",
      ),
      t(
        "Place the page in good light, hold the camera flat above it, and fill the frame. Then try again.",
        "पेज को अच्छी रोशनी में रखें, कैमरा सीधा ऊपर रखें और पूरा पेज फ़्रेम में लें। फिर कोशिश करें।",
        "Page ko achhi roshni mein rakhein, camera seedha upar rakhein aur poora page frame mein lein. Phir try karein.",
      ),
    ],
    incomplete: [
      t(
        "Some pages could not be read",
        "कुछ पेज पढ़े नहीं जा सके",
        "Kuch pages padhe nahi ja sake",
      ),
      t(
        "Check that the file has 20 pages or fewer. If it does, upload a clearer copy.",
        "देखें कि फ़ाइल में 20 या उससे कम पेज हों। अगर हैं, तो साफ़ कॉपी अपलोड करें।",
        "Dekhein ki file mein 20 ya usse kam pages hon. Agar hain, toh saaf copy upload karein.",
      ),
    ],
    too_much_text: [
      t(
        "This file has too much text",
        "इस फ़ाइल में बहुत ज़्यादा टेक्स्ट है",
        "Is file mein bahut zyada text hai",
      ),
      t(
        "Upload a shorter part, such as one chapter.",
        "छोटा हिस्सा अपलोड करें, जैसे एक अध्याय।",
        "Chhota hissa upload karein, jaise ek chapter.",
      ),
    ],
    supervised_review: [
      t(
        "This file can’t be used in supervised study",
        "यह फ़ाइल निगरानी वाली पढ़ाई में नहीं चल सकती",
        "Yeh file supervised study mein nahi chal sakti",
      ),
      unsuitable(t),
    ],
    invalid_file: [
      t(
        "The file could not be opened",
        "फ़ाइल खुल नहीं सकी",
        "File khul nahi saki",
      ),
      t(
        "It may be damaged or locked with a password. Save a new copy without a password and upload that.",
        "फ़ाइल ख़राब या पासवर्ड से बंद हो सकती है। बिना पासवर्ड वाली नई कॉपी अपलोड करें।",
        "File kharab ya password se lock ho sakti hai. Bina password wali nayi copy upload karein.",
      ),
    ],
    timeout: [
      t(
        "Reading took too long",
        "पढ़ने में बहुत समय लगा",
        "Padhne mein bahut time laga",
      ),
      t(
        "Upload the file again. A shorter file is faster to read.",
        "फ़ाइल फिर अपलोड करें। छोटी फ़ाइल जल्दी पढ़ी जाती है।",
        "File phir upload karein. Chhoti file jaldi padhi jaati hai.",
      ),
    ],
    provider_unavailable: [
      t(
        "The reading service is not available",
        "पढ़ने की सेवा अभी उपलब्ध नहीं है",
        "Reading service abhi available nahi hai",
      ),
      t(
        "There is nothing wrong with your file. Upload it again in a few minutes.",
        "आपकी फ़ाइल में कोई समस्या नहीं है। कुछ मिनट बाद फिर अपलोड करें।",
        "Aapki file mein koi problem nahi hai. Kuch minute baad phir upload karein.",
      ),
    ],
  };
  return (
    known[error ?? ""] ?? [
      t(
        "The file could not be read",
        "फ़ाइल पढ़ी नहीं जा सकी",
        "File padhi nahi ja saki",
      ),
      t(
        "Upload it again, or try a clearer copy.",
        "इसे फिर अपलोड करें या साफ़ कॉपी आज़माएँ।",
        "Ise phir upload karein ya saaf copy try karein.",
      ),
    ]
  );
}

const unsuitable = (t: Translator) =>
  t(
    "I could not confirm that it suits your age group. Choose a different file with your parent or guardian.",
    "यह आपकी उम्र के लिए ठीक है या नहीं, इसकी पुष्टि नहीं हो सकी। अभिभावक के साथ दूसरी फ़ाइल चुनें।",
    "Yeh aapki age ke liye theek hai ya nahi, confirm nahi ho saka. Guardian ke saath doosri file chunein.",
  );

/** A failed upload, by HTTP status. Status 0 means that the server did not answer. */
export function uploadError(t: Translator, status: number) {
  const known: Record<number, string> = {
    409: t(
      "Your library is full. Remove a file, then try again.",
      "आपकी लाइब्रेरी भर गई है। एक फ़ाइल हटाकर फिर कोशिश करें।",
      "Aapki library bhar gayi hai. Ek file hatakar phir try karein.",
    ),
    413: fill(t(
      "This file is larger than {limit} MB. Choose a smaller one, or export only the pages you need.",
      "यह फ़ाइल {limit} MB से बड़ी है। छोटी फ़ाइल चुनें या केवल ज़रूरी पेज निकालें।",
      "Yeh file {limit} MB se badi hai. Chhoti file chunein ya sirf zaroori pages export karein.",
    ), { limit: uploadMiB }),
    415: t(
      "This file type is not supported. Choose a PDF, PNG or JPEG.",
      "यह फ़ाइल प्रकार नहीं चलता। PDF, PNG या JPEG चुनें।",
      "Yeh file type support nahi hota. PDF, PNG ya JPEG chunein.",
    ),
    422: t(
      "This file name can’t be used. Rename the file, then choose it again.",
      "यह फ़ाइल नाम नहीं चल सकता। फ़ाइल का नाम बदलकर उसे फिर चुनें।",
      "Yeh file name nahi chal sakta. File ka naam badalkar use phir chunein.",
    ),
    429: t(
      "That is a lot of uploads. Wait a minute, then try again.",
      "बहुत सारे अपलोड हो गए। एक मिनट रुककर फिर कोशिश करें।",
      "Bahut saare uploads ho gaye. Ek minute rukkar phir try karein.",
    ),
    503: t(
      "Document reading is not available right now. Your file is still selected, so you can try again.",
      "अभी दस्तावेज़ पढ़ने की सेवा उपलब्ध नहीं है। फ़ाइल चुनी हुई है, आप फिर कोशिश कर सकते हैं।",
      "Abhi document reading available nahi hai. File chuni hui hai, aap phir try kar sakte hain.",
    ),
  };
  return (
    known[status] ??
    t(
      "The upload stopped. Check your connection and try again.",
      "अपलोड रुक गया। कनेक्शन जाँचकर फिर कोशिश करें।",
      "Upload ruk gaya. Connection check karke phir try karein.",
    )
  );
}

/** A lesson that did not start from a file. The question and the pages stay in the composer. */
export function startError(t: Translator, status: number, adult: boolean) {
  if (status === 404)
    return t(
      "This file is no longer in your library.",
      "यह फ़ाइल अब आपकी लाइब्रेरी में नहीं है।",
      "Yeh file ab aapki library mein nahi hai.",
    );
  if (status === 429)
    return t(
      "That is a lot of requests. Wait a minute, then try again.",
      "बहुत सारे अनुरोध हो गए। एक मिनट रुककर फिर कोशिश करें।",
      "Bahut saare requests ho gaye. Ek minute rukkar phir try karein.",
    );
  if (status === 422 && !adult) return unsuitable(t);
  // 503 means that no lesson plan came out of these pages.
  if ([409, 422, 503].includes(status))
    return t(
      "Could not build a lesson from this material. Try a smaller page range.",
      "इस सामग्री से पाठ नहीं बन सका। कम पेज चुनकर कोशिश करें।",
      "Is material se lesson nahi ban saka. Kam pages chunkar try karein.",
    );
  return t(
    "The tutor is not available right now. Your question and pages are still here, so you can try again.",
    "शिक्षक अभी उपलब्ध नहीं है। आपका सवाल और पेज यहीं हैं, आप फिर कोशिश कर सकते हैं।",
    "Tutor abhi available nahi hai. Aapka sawaal aur pages yahin hain, aap phir try kar sakte hain.",
  );
}
