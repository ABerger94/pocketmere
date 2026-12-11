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
  is_model_output?: boolean;
  generation?: GenerationOrigin | null;
}

export interface GenerationOrigin {
  candidate_id: number;
  run_id: number;
  transformation: string;
  parent_smiles: string;
  similarity_to_seed: number | null;
  is_novel_vs_library: boolean;
  generator_name: string;
  generator_version: string;
  generator_tier: string;
  method_label: string;
  seed: number;
  is_model_output: boolean;
}

export interface GeneratorInfo {
  name: string;
  version: string;
  tier: string;
  method: string;
  available: boolean;
  reason: string | null;
}

export interface GenerationCandidate {
  id: number;
  run_id: number;
  molecule_id: number;
  rank_in_run: number;
  transformation: string;
  parent_smiles: string;
  similarity_to_seed: number | null;
  is_novel_vs_library: boolean;
  is_model_output: boolean;
  canonical_smiles: string;
  formula: string;
  molecule_name: string | null;
  molecule_source_label: string;
}

export interface GenerationRun {
  id: number;
  generator_name: string;
  generator_version: string;
  generator_tier: string;
  method_label: string;
  seed_smiles: string;
  seed: number;
  status: string;
  status_detail: string | null;
  requested_count: number;
  produced_count: number;
  pool_size: number | null;
  rejected: Record<string, number>;
  elapsed_s: number | null;
  is_model_output: boolean;
  candidates: GenerationCandidate[];
}

export interface AdmetPrediction {
  endpoint: string;
  label: string;
  task: string;
  higher_is_concerning: boolean;
  value: number;
  unit: string;
  model_name: string;
  model_version: string;
  training_data: string;
  uncertainty: number | null;
  uncertainty_kind: string;
  applicability: string;
  applicability_score: number;
}

export interface AdmetResult {
  backend: string;
  ready: boolean;
  predictions: AdmetPrediction[];
  note?: string;
}

export interface AdmetBackend {
  name: string;
  endpoints_ready: string[];
}

export interface AdmetBackendsInfo {
  backends: AdmetBackend[];
  all_endpoints: { key: string; label: string; task: string; unit: string }[];
  note: string;
}

export interface Target {
  id: number;
  created_at: string;
  chembl_target_id: string | null;
  uniprot_accession: string | null;
  pref_name: string;
  organism: string | null;
  target_type: string | null;
  review_state: string;
  cache_dir: string;
}

export interface TargetStructure {
  id: number;
  source: string;
  source_id: string;
  file_format: string;
  sha256: string;
  title: string | null;
  method: string | null;
  resolution: number | null;
  retrieved_at: string;
  cached: boolean;
}

export interface TargetLigand {
  id: number;
  chembl_molecule_id: string | null;
  smiles: string | null;
  pref_name: string | null;
  activity_type: string | null;
  activity_value: number | null;
  activity_unit: string | null;
  assay_chembl_id: string | null;
  is_cocrystal: number;
  pdb_ligand_code: string | null;
}

export interface Pocket {
  id: number;
  structure_id: number;
  kind: string;
  definition: { center?: number[]; size?: number[]; residues?: (string | number)[]; [k: string]: unknown };
  derived_from: string | null;
}

export interface TargetBundle {
  target: Target;
  structures: TargetStructure[];
  ligands: TargetLigand[];
  pockets: Pocket[];
}

export interface DockingPose {
  id: number;
  mode_rank: number;
  affinity_kcal_mol: number;
  rmsd_lb: number | null;
  rmsd_ub: number | null;
  pose_sdf_path: string | null;
}

export interface DockingRun {
  id: number;
  target_id: number;
  structure_id: number;
  pocket_id: number;
  ligand_source: string;
  ligand_ref: string;
  engine_name: string;
  engine_version: string;
  engine_tier: string;
  box_center: number[];
  box_size: number[];
  seed: number;
  status: string;
  status_detail: string | null;
  review_state: string;
  params: Record<string, unknown>;
  poses: DockingPose[];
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

export interface RankingFlag {
  kind: string;
  detail: string;
  value: number | null;
  threshold: number | null;
}

export interface RankingCandidate {
  rank: number | null;
  candidate_key: string;
  label: string;
  smiles: string | null;
  molecule_id: number | null;
  support_class: "measured" | "robust" | "moderate" | "thin" | "unranked";
  best_affinity_kcal_mol: number | null;
  uncertainty_kcal_mol: number | null;
  adjusted_affinity_kcal_mol: number | null;
  pose_spread_kcal_mol?: number;
  replicate_spread_kcal_mol?: number | null;
  replicate_note?: string | null;
  engine?: string;
  best_run_id?: number;
  n_runs: number;
  n_successful_runs: number;
  failed_runs: { run_id: number; status: string; status_detail: string | null }[];
  admet_status: string;
  property_coverage: {
    status: "complete" | "partial" | "missing";
    endpoints_present: string[];
    endpoints_missing: string[];
    n_present: number;
    n_total: number;
  };
  admet: {
    endpoint: string;
    value: number | null;
    unit: string;
    model_name: string;
    model_version: string;
    uncertainty: number | null;
  }[];
  flags: RankingFlag[];
  measured_activity: {
    activity_type: string | null;
    activity_value: number | null;
    activity_unit: string | null;
    chembl_molecule_id: string | null;
    assay_chembl_id: string | null;
  } | null;
  explanation: string | null;
  review_state: string;
  is_model_output?: boolean;
  generation?: GenerationOrigin | null;
}

export interface RankingResult {
  target: Target;
  generated_at: string;
  code_version: string;
  method: string;
  candidates: RankingCandidate[];
  disclaimer: string;
}
