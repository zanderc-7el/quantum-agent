// Dispatch for one parsed model action. The Brain owns the loop, budgets and
// the final/proposal gate; this module owns what each tool name actually does
// and returns the raw result before it is bounded into an observation.
//
// Every branch treats tool arguments as untrusted. Validators throw; the caller
// converts throws into {ok:false,error} without executing anything.
import {validateLocalAgentToolArguments} from '../../../vendor/ziyor/upstream/src/feature/local-model/domain/local-agent-tool-validation.ts';
import {validateInput, validateDecision} from '../validation.mjs';
import {auditReaderText} from '../reader-writing.mjs';
import {documentDirectory, documentExcerpt, validateDocumentArguments} from '../document-tools.mjs';
import {inspectionNames, proposalNames} from './tool-schemas.mjs';
import {validateWorkspaceProposal, proposalKey} from './workspace-validation.mjs';
import {findObservation} from './observations.mjs';

const PROPOSAL_NOTE =
  '提案仅暂存在本轮模型服务；final.proposals必须包含此提案才会提交控制器，之后控制器独立校验用户授权和当前配置。不要重复调用相同工具，不要声称已提交或已执行。';

// Shared argument gate for every tool call, including proposals.
export function checkArguments(tool, args, definition) {
  if (!definition) throw new Error('tool_not_allowed');
  validateInput(args);
  if (Object.keys(args).some(key => !Object.hasOwn(definition.inputSchema.properties, key))) {
    throw new Error('unknown_tool_argument');
  }
  const validation = validateLocalAgentToolArguments({name: tool, arguments: args}, definition);
  if (!validation.ok) throw new Error('tool_arguments_invalid');
}

// Workspace read tools. Returns undefined when the tool is not one of these so
// the caller can fall through to the shared tools below.
async function dispatchWorkspaceRead({brain, context, action}) {
  if (inspectionNames.has(action.tool)) {
    const sourceTools = action.tool.endsWith('_source') || action.tool === 'list_source_files';
    const executed = await (sourceTools ? brain.sourceTools : brain.runtimeTools).execute(action.tool, action.arguments, context);
    return {ok: true, ...executed};
  }

  if (action.tool === 'list_workspace') {
    let documents = documentDirectory(context.documents || []).items;
    let documentCatalog = {ok: true, scope: 'conversation_attachments'};
    if (context.scope?.kind === 'workspace') {
      try {
        const catalog = await brain.runtimeTools.execute('list_documents', {}, context);
        documents = catalog.data.items;
        documentCatalog = {
          ok: true,
          scope: 'workspace_uploads',
          page: catalog.data.page,
          source: catalog.source,
          checkedAt: catalog.checkedAt,
        };
      } catch (error) {
        documents = null;
        documentCatalog = {ok: false, scope: 'workspace_uploads', error: error.message};
      }
    }
    return {
      ok: true,
      workspace: {
        scope: context.scope,
        execution: context.execution,
        selectedWorkflowId: context.selectedWorkflowId,
        documents,
        documentCatalog,
        attachedDocumentIds: (context.documents || []).map(document => document.id),
        workflows: context.workflows || [],
        campaigns: context.campaigns || [],
        chips: context.chips || [],
        deployments: context.deployments || [],
      },
    };
  }

  if (action.tool === 'list_documents') {
    validateDocumentArguments(action.arguments);
    if (context.scope?.kind === 'workspace') return brain.runtimeTools.execute(action.tool, action.arguments, context);
    return {ok: true, scope: 'conversation_attachments', data: documentDirectory(context.documents || [], action.arguments)};
  }

  if (action.tool === 'read_document') {
    validateDocumentArguments(action.arguments, true);
    if (context.scope?.kind === 'workspace') {
      const read = await brain.runtimeTools.execute(action.tool, action.arguments, context);
      const {data, ...metadata} = read;
      return {...metadata, document: data};
    }
    const document = (context.documents || []).find(item => item.id === action.arguments.documentId);
    if (!document) return {ok: false, error: 'unknown_document_id'};
    const excerpt = Object.keys(action.arguments).length > 1 ? documentExcerpt(document, action.arguments) : document;
    return {ok: true, scope: 'conversation_attachments', document: excerpt};
  }

  return undefined;
}

// Write tools never execute here. They are validated and staged; the final
// answer must carry them back verbatim before the controller sees anything.
function stageProposal({brain, state, pendingProposals, context, action}) {
  const proposal = validateWorkspaceProposal({tool: action.tool, arguments: action.arguments});
  if (action.tool === 'analyze_import' && !(context.documents || []).some(doc => doc.id === proposal.arguments.documentId)) {
    throw new Error('unknown_document_id');
  }
  const key = proposalKey(proposal);
  const duplicate = pendingProposals.has(key);
  pendingProposals.set(key, proposal);
  if (!duplicate) brain.store.event(state.sessionId, 'workspace_proposal', {proposal, executed: false});
  return {
    ok: true,
    status: 'proposed',
    proposal,
    executed: false,
    ...(duplicate ? {duplicate: true} : {}),
    note: PROPOSAL_NOTE,
  };
}

// Decide-mode tools plus the few plain-context tools shared by every mode.
async function dispatchShared({brain, kind, input, context, action, pendingProposals, state}) {
  if (kind === 'decide' && action.tool === 'search_historical_measurements') {
    if (state.historyCalls++ >= 2) throw new Error('history_query_limit');
    return brain.decisionHistory.execute(action.arguments, input);
  }
  if (action.tool === 'list_rules') return {ok: true, rules: context.rules || []};
  if (action.tool === 'inspect_observation') {
    const found = findObservation(context.observations, action.arguments.evidenceId);
    return found ? {ok: true, observation: found} : {ok: false, error: 'unknown_evidence_id'};
  }
  if (action.tool === 'audit_reader_text') {
    // The audit is kept on the run state so the final can be matched exactly.
    const audit = auditReaderText(action.arguments, context);
    state.writingAudit = audit;
    brain.store.event(state.sessionId, 'reader_text_audited', {...action.arguments, ...audit});
    return audit;
  }
  if (pendingProposals) return undefined;
  if (kind !== 'decide') throw new Error('proposal_only_in_decide');
  return {ok: true, decision: validateDecision(action.arguments.decision, input), note: '仅校验候选；未执行、未改变实验状态'};
}

// Execute one action and return its result. Throws are caught by the caller.
export async function executeTool({brain, kind, input, context, action, definition, pendingProposals, state}) {
  checkArguments(action.tool, action.arguments, definition);

  if (kind === 'workspace') {
    const read = await dispatchWorkspaceRead({brain, context, action});
    if (read !== undefined) return read;
    if (proposalNames.has(action.tool)) return stageProposal({brain, state, pendingProposals, context, action});
  }

  const shared = await dispatchShared({brain, kind, input, context, action, pendingProposals, state});
  if (shared !== undefined) return shared;

  // decide/proposal path: the only remaining tool is validate_proposal.
  if (action.tool === 'validate_proposal') {
    if (kind !== 'decide') throw new Error('proposal_only_in_decide');
    return {ok: true, decision: validateDecision(action.arguments.decision, input), note: '仅校验候选；未执行、未改变实验状态'};
  }
  throw new Error('tool_not_allowed');
}
