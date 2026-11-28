// vocabulary.js — işaret id'si -> ekranda gösterilecek Türkçe yazım.
// Kaynak: ml/vocabulary.csv (id ve turkce sütunları). Bu dosya onun KOPYASIDIR;
// Emir CSV'yi değiştirirse burası da güncellenmeli. tests/logic.test.js iki
// dosyanın aynı olduğunu denetler.
(function (root) {
  'use strict';
  const SIGN_VOCABULARY = {
    // Kişiler
    BEN: "Ben",
    SEN: "Sen",
    AILE: "Aile",
    ANNE: "Anne",
    BABA: "Baba",
    COCUK: "Çocuk",
    // Soru / yanıt
    NEREDE: "Nerede",
    NE: "Ne",
    KIM: "Kim",
    EVET: "Evet",
    HAYIR: "Hayır",
    VAR: "Var",
    YOK: "Yok",
    // Fiiller
    ISTEMEK: "İstemek",
    YARDIM: "Yardım",
    GITMEK: "Gitmek",
    GELMEK: "Gelmek",
    IHTIYAC: "İhtiyaç",
    // Afet
    ACIL: "Acil",
    DEPREM: "Deprem",
    YANGIN: "Yangın",
    SEL: "Sel",
    TEHLIKE: "Tehlike",
    KAYIP: "Kayıp",
    GUVENLI: "Güvenli",
    CIKIS: "Çıkış",
    ENKAZ: "Enkaz",
    ELEKTRIK: "Elektrik",
    ICERDE: "İçerde",
    // Sağlık
    YARALI: "Yaralı",
    AGRI: "Ağrı",
    KAN: "Kan",
    NEFES: "Nefes",
    HASTA: "Hasta",
    ILAC: "İlaç",
    DOKTOR: "Doktor",
    HASTANE: "Hastane",
    DIYABET: "Diyabet",
    INSULIN: "İnsülin",
    ALERJI: "Alerji",
    HAMILE: "Hamile",
    SOL: "Sol",
    KOL: "Kol",
    UYUSMAK: "Uyuşmak",
    TIP: "Tip",
    ELMA: "Elma",
    ISITME: "İşitme",
    ENGELLI: "Engelli",
    // Ekipler / iletişim
    AMBULANS: "Ambulans",
    POLIS: "Polis",
    ITFAIYE: "İtfaiye",
    // İhtiyaç
    SU: "Su",
    // Selamlama
    MERHABA: "Merhaba",
    GUNAYDIN: "Günaydın",
    AKSAM: "Akşam",
    GECE: "Gece",
    LUTFEN: "Lütfen",
    TESEKKUR: "Teşekkür",
    OZUR: "Özür",
    // Alfabe
    HARF_A: "A",
    HARF_B: "B",
    HARF_C: "C",
    HARF_C_CENGELLI: "Ç",
    HARF_D: "D",
    HARF_E: "E",
    HARF_F: "F",
    HARF_G: "G",
    HARF_H: "H",
    HARF_I_NOKTASIZ: "I",
    HARF_I_NOKTALI: "İ",
    // Cümleler (bütün olarak tanınır)
    CUMLE_02: "Suda elektrik var.",
    CUMLE_03: "Sol kolum uyuşuyor.",
    CUMLE_04: "Annem içerde.",
    CUMLE_05: "Tip 1 diyabetim var.",
    CUMLE_06: "İnsüline ihtiyacım var.",
    CUMLE_07: "Elmaya alerjim var.",
    CUMLE_08: "Hamileyim.",
    CUMLE_09: "İşitme engelliyim.",
  };
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = SIGN_VOCABULARY;
  } else {
    root.SIGN_VOCABULARY = SIGN_VOCABULARY;
  }
})(typeof window !== 'undefined' ? window : globalThis);
