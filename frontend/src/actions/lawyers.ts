import { api } from "./api";

export interface Lawyer {
  id: string;
  full_name: string;
  bar: string;
  bar_number?: string | null;
  wilaya: string;
  domains: string[];
  languages: string[];
  bio?: string | null;
  email?: string | null;
  phone?: string | null;
  website?: string | null;
  bar_verified: boolean;
  updated_at: string;
  published?: boolean;
}

export interface LawyerInput {
  full_name: string;
  bar: string;
  bar_number?: string | null;
  wilaya: string;
  domains: string[];
  languages: string[];
  bio?: string | null;
  email?: string | null;
  phone?: string | null;
  website?: string | null;
  published: boolean;
}

export interface LawDomainOption {
  slug: string;
  name: string;
  name_fr?: string | null;
  name_ar?: string | null;
}

export interface LawyerFilters {
  domain?: string;
  wilaya?: string;
  language?: string;
  q?: string;
}

export const lawyerActions = {
  list(filters: LawyerFilters): Promise<{ total: number; lawyers: Lawyer[] }> {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(filters)) if (v) params.set(k, v);
    return api.get(`/lawyers?${params}`);
  },
  domains(): Promise<{ domains: LawDomainOption[]; languages: string[] }> {
    return api.get("/lawyers/domains");
  },
  async mine(): Promise<Lawyer | null> {
    try {
      return await api.get<Lawyer>("/lawyers/me");
    } catch (e) {
      // 404: no profile yet, which is a normal state, not an error.
      if (e instanceof Error && e.message.includes('"code":404')) return null;
      throw e;
    }
  },
  save(body: LawyerInput): Promise<Lawyer> {
    return api.put("/lawyers/me", body);
  },
  remove(): Promise<{ deleted: boolean }> {
    return api.delete("/lawyers/me");
  },
};

export const LANGUAGE_LABELS: Record<string, string> = { ar: "العربية", fr: "Français", en: "English", ber: "Tamazight" };

// The 58 wilayas (2019 division), for the directory's filter and the form.
export const WILAYAS = [
  "Adrar", "Chlef", "Laghouat", "Oum El Bouaghi", "Batna", "Béjaïa", "Biskra", "Béchar", "Blida", "Bouira",
  "Tamanrasset", "Tébessa", "Tlemcen", "Tiaret", "Tizi Ouzou", "Alger", "Djelfa", "Jijel", "Sétif", "Saïda",
  "Skikda", "Sidi Bel Abbès", "Annaba", "Guelma", "Constantine", "Médéa", "Mostaganem", "M'Sila", "Mascara",
  "Ouargla", "Oran", "El Bayadh", "Illizi", "Bordj Bou Arréridj", "Boumerdès", "El Tarf", "Tindouf",
  "Tissemsilt", "El Oued", "Khenchela", "Souk Ahras", "Tipaza", "Mila", "Aïn Defla", "Naâma", "Aïn Témouchent",
  "Ghardaïa", "Relizane", "Timimoun", "Bordj Badji Mokhtar", "Ouled Djellal", "Béni Abbès", "In Salah",
  "In Guezzam", "Touggourt", "Djanet", "El M'Ghair", "El Meniaa",
];
