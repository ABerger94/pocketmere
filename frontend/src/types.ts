export interface DescriptorItem {
  endpoint: string;
  value: number;
  unit: string;
  model_name: string;
  model_version: string;
  method?: string | null;
  uncertainty?: number | null;
  uncertainty_kind: string;
}

export interface Flags {
  lipinski: {
    mw_le_500: boolean;
    logp_le_5: boolean;
    hbd_le_5: boolean;
    hba_le_10: boolean;
    violations: number;
    passes: boolean;
    rule: string;
  };
  veber: {
    rotatable_bonds_le_10: boolean;
    tpsa_le_140: boolean;
    passes: boolean;
    rule: string;
  };
}

export interface Molecule {
  id: number;
  created_at: string;
  name: string | null;
  input_kind: string;
  input_value: string;
  canonical_smiles: string;
  inchikey: string | null;
  formula: string;
  source_label: string;
  source_ref: string | null;
  descriptors: DescriptorItem[];
  flags: Flags;
  created: boolean;
}

export interface Health {
  status: string;
  app_version: string;
  code_version: string;
  rdkit_version: string;
  db_path: string;
  disk_free_gb: number;
  disclaimer: string;
}
