// Workspace proposal/final validators. The upstream validator only checks
// top-level types; these functions add the nested-schema and pending-proposal
// boundary that the controller relies on.
import {validateLocalAgentToolArguments} from '../../../vendor/ziyor/upstream/src/feature/local-model/domain/local-agent-tool-validation.ts';
import {record, validateInput} from '../validation.mjs';
import {workspaceDefinitions, proposalNames} from './tool-schemas.mjs';
function validateSchema(value,schema){
  const type=value===null?'null':Array.isArray(value)?'array':typeof value;
  if(schema.type&&!(Array.isArray(schema.type)?schema.type:[schema.type]).includes(type))throw new Error('invalid_proposal_type');
  if(schema.enum&&!schema.enum.includes(value))throw new Error('invalid_proposal_enum');
  if(type==='number'&&!Number.isFinite(value))throw new Error('invalid_proposal_number');
  if(type==='string'&&(!value.trim()||value.length>200))throw new Error('invalid_proposal_string');
  if(type==='array'){
    if(!value.length||value.length>1024)throw new Error('invalid_proposal_array');
    if(schema.items)for(const row of value)validateSchema(row,schema.items);
  }
  if(type==='object'){
    for(const key of schema.required??[])if(!Object.hasOwn(value,key))throw new Error('invalid_workspace_proposal_arguments');
    for(const [key,item] of Object.entries(value)){
      const child=schema.properties?.[key];
      if(!child&&schema.additionalProperties===false)throw new Error('unknown_proposal_argument');
      if(child)validateSchema(item,child);
    }
  }
}
// Never slice serialized JSON: documents and result payloads can exceed the
// model observation budget. Preserve valid JSON and explicitly mark previews.
function validateWorkspaceProposal(value){
  validateInput(value);
  if(Object.keys(value).some(k=>!['tool','arguments'].includes(k)))throw new Error('unknown_proposal_field');
  const definition=workspaceDefinitions.find(d=>proposalNames.has(d.name)&&d.name===value.tool);
  if(!definition||!record(value.arguments))throw new Error('invalid_workspace_proposal');
  if(Object.keys(value.arguments).some(k=>!Object.hasOwn(definition.inputSchema.properties,k)))throw new Error('unknown_proposal_argument');
  const checked=validateLocalAgentToolArguments({name:value.tool,arguments:value.arguments},definition);
  if(!checked.ok)throw new Error('invalid_workspace_proposal_arguments');
  validateSchema(value.arguments,definition.inputSchema);
  if(value.tool==='run_manual_step'&&(!Number.isInteger(value.arguments.expectedRevision)||value.arguments.expectedRevision<1))throw new Error('invalid_manual_step_revision');
  for(const [key,v] of Object.entries(value.arguments)){
    const allowed=definition.inputSchema.properties[key]?.enum;
    if(allowed&&!allowed.includes(v))throw new Error('invalid_proposal_enum');
    if(typeof v==='string'&&(!v.trim()||v.length>200))throw new Error('invalid_proposal_string');
    if(key==='resourceIds'&&(!v.length||v.length>1024||new Set(v).size!==v.length||v.some(id=>typeof id!=='string'||!id.trim()||id.length>200)))throw new Error('invalid_proposal_resources');
  }
  return {tool:value.tool,arguments:structuredClone(value.arguments)};
}
// Stable key for de-duplication: object keys sorted at every depth.
function proposalKey(value) {
  const sortKeys = (_key, item) =>
    record(item) ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item;
  return JSON.stringify(value, sortKeys);
}
function validateWorkspaceFinal(value,pendingProposals){
  validateInput(value);
  const wellFormed =
    !Object.keys(value).some(key => !['message', 'proposals'].includes(key)) &&
    typeof value.message === 'string' &&
    value.message.trim().length > 0 &&
    value.message.length <= 20000 &&
    Array.isArray(value.proposals) &&
    value.proposals.length <= 20;
  if (!wellFormed) throw new Error('invalid_workspace_result');
  if(/\b(?:resourceIds|chipVersionId|deploymentVersionId|coverage|full)\b/i.test(value.message))throw new Error('invalid_workspace_reader_terminology');
  const unique=new Map(value.proposals.map(validateWorkspaceProposal).map(proposal=>[proposalKey(proposal),proposal]));
  // Tool calls only stage proposals. A final that drops one is not a successful
  // controller handoff; require the model to repair it rather than silently
  // performing actions inferred from its prose.
  if (pendingProposals && [...pendingProposals.keys()].some(key => !unique.has(key))) {
    throw new Error('pending_proposals_omitted');
  }
  return {message:value.message,proposals:[...unique.values()]};
}
function validateStructureFinal(value){
  validateInput(value);
  const wellFormed =
    !Object.keys(value).some(key => !['draft', 'issues'].includes(key)) &&
    record(value.draft) &&
    Array.isArray(value.issues) &&
    value.issues.length <= 1024 &&
    !value.issues.some(item => typeof item !== 'string' && !record(item));
  if (!wellFormed) throw new Error('invalid_structure_result');
  return {draft:value.draft,issues:value.issues};
}

export {validateWorkspaceProposal, proposalKey, validateWorkspaceFinal, validateStructureFinal};
