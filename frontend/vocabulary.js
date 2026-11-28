// vocabulary.js — işaret id'si -> ekranda gösterilecek Türkçe yazım.
// Kaynak: ml/vocabulary.csv (id ve turkce sütunları). Bu dosya onun KOPYASIDIR;
// Emir CSV'yi değiştirirse burası da güncellenmeli. tests/logic.test.js iki
// dosyanın aynı olduğunu denetler.
(function (root) {
  'use strict';
  const SIGN_VOCABULARY = {
    BEN: "Ben",
    SEN: "Sen",
    AILE: "Aile",
    ANNE: "Anne",
    BABA: "Baba",
    COCUK: "Çocuk",
    NEREDE: "Nerede",
    NE: "Ne",
    KIM: "Kim",
    EVET: "Evet",
    HAYIR: "Hayır",
    VAR: "Var",
    YOK: "Yok",
    DEGIL: "Değil",
    TAMAM: "Tamam",
    ISTEMEK: "İstemek",
    YARDIM: "Yardım",
    GITMEK: "Gitmek",
    GELMEK: "Gelmek",
    BILMEK: "Bilmek",
    BEKLEMEK: "Beklemek",
    ARAMAK: "Aramak",
    KORKMAK: "Korkmak",
    ANLAMAK: "Anlamak",
    ACIL: "Acil",
    DEPREM: "Deprem",
    YANGIN: "Yangın",
    SEL: "Sel",
    DUMAN: "Duman",
    TEHLIKE: "Tehlike",
    BINA: "Bina",
    MAHSUR: "Mahsur",
    KAYIP: "Kayıp",
    GUVENLI: "Güvenli",
    CIKIS: "Çıkış",
    YARALI: "Yaralı",
    AGRI: "Ağrı",
    KAN: "Kan",
    NEFES: "Nefes",
    HASTA: "Hasta",
    ILAC: "İlaç",
    DOKTOR: "Doktor",
    HASTANE: "Hastane",
    AMBULANS: "Ambulans",
    POLIS: "Polis",
    ITFAIYE: "İtfaiye",
    SAGIR: "Sağır",
    SU: "Su",
    YEMEK: "Yemek",
    SOGUK: "Soğuk",
  };
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = SIGN_VOCABULARY;
  } else {
    root.SIGN_VOCABULARY = SIGN_VOCABULARY;
  }
})(typeof window !== 'undefined' ? window : globalThis);
