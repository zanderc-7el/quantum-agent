// Tool schemas exposed to the model. Kept separate from the run loop so the
// prompt text and the JSON-schema surface can be reviewed on their own.
//
// `definitions` is the decision/chat surface (proposals are only validated);
// `workspaceDefinitions` adds the workspace read and write tools. Write tools
// never execute here: the controller validates and runs them.
import {inspectionDefinitions, workspaceReadDefinitions} from '../read-tool-definitions.mjs';

const object = (properties, required) => ({
  type: 'object',
  ...(required ? {required} : {}),
  properties,
  additionalProperties: false,
});

const stringArray = {type: 'array', items: {type: 'string'}};
const optionalString = {type: 'string'};

const inspectionNames = new Set(inspectionDefinitions.map(definition => definition.name));

const definitions = [
  {name: 'list_rules', inputSchema: object({})},
  {name: 'inspect_observation', inputSchema: object({evidenceId: {type: 'string'}}, ['evidenceId'])},
  {name: 'validate_proposal', inputSchema: object({decision: {type: 'object'}}, ['decision'])},
];

const workspaceDefinitions = [
  ...workspaceReadDefinitions,
  {
    name: 'analyze_import',
    inputSchema: object({documentId: {type: 'string'}}, ['documentId']),
  },
  {
    name: 'start_measurement',
    inputSchema: object(
      {
        resourceIds: stringArray,
        policy: {type: 'string', enum: ['strict', 'autopilot']},
      },
      ['resourceIds'],
    ),
  },
  {
    name: 'workflow_action',
    inputSchema: object(
      {
        workflowId: {type: 'string'},
        action: {type: 'string', enum: ['pause', 'resume', 'abort']},
      },
      ['workflowId', 'action'],
    ),
  },
  {
    name: 'run_manual_step',
    inputSchema: object(
      {
        workflowId: {type: 'string'},
        nodeId: {type: 'string'},
        expectedRevision: {type: 'number'},
        expectedAttemptId: {type: ['string', 'null']},
        remeasure: {type: 'boolean'},
      },
      ['workflowId', 'nodeId', 'expectedRevision', 'expectedAttemptId', 'remeasure'],
    ),
  },
  {
    name: 'create_campaign',
    inputSchema: object(
      {
        name: {type: 'string'},
        chipVersionId: {type: 'string'},
        deploymentVersionId: {type: 'string'},
        resourceIds: stringArray,
        coverage: {type: 'string', enum: ['full']},
        policy: {type: 'string', enum: ['strict', 'threshold', 'autopilot']},
      },
      ['name', 'chipVersionId', 'deploymentVersionId', 'resourceIds', 'coverage'],
    ),
  },
  {
    name: 'campaign_action',
    inputSchema: object(
      {
        campaignId: {type: 'string'},
        action: {type: 'string', enum: ['start', 'pause', 'resume', 'abort', 'skip']},
        resourceIds: stringArray,
      },
      ['campaignId', 'action'],
    ),
  },
  {
    name: 'save_chip_draft',
    inputSchema: object(
      {
        chipId: optionalString,
        draft: object(
          {
            name: {type: 'string'},
            qubits: {
              type: 'array',
              items: object(
                {
                  id: {type: 'string'},
                  label: optionalString,
                  physicalId: {type: ['string', 'null']},
                  busId: {type: ['string', 'null']},
                  identityStatus: {type: 'string', enum: ['unresolved', 'confirmed']},
                  parameters: {type: 'object'},
                },
                ['id', 'parameters'],
              ),
            },
          },
          ['name', 'qubits'],
        ),
      },
      ['draft'],
    ),
  },
  {
    name: 'save_deployment_draft',
    inputSchema: object(
      {
        deploymentId: optionalString,
        draft: object(
          {
            name: {type: 'string'},
            machine: optionalString,
            instrument: {type: 'object'},
            routes: {type: 'object'},
            wiringConfirmed: {type: 'boolean'},
          },
          ['name', 'instrument', 'routes'],
        ),
      },
      ['draft'],
    ),
  },
  {
    name: 'publish_configuration',
    inputSchema: object(
      {
        kind: {type: 'string', enum: ['chip', 'deployment']},
        configurationId: {type: 'string'},
      },
      ['kind', 'configurationId'],
    ),
  },
  {
    name: 'export_report',
    inputSchema: object(
      {
        workflowId: {type: 'string'},
        plotsPerAppendix: {type: 'number', enum: [16, 64]},
      },
      ['workflowId'],
    ),
  },
];

const proposalNames = new Set([
  'create_campaign',
  'campaign_action',
  'analyze_import',
  'start_measurement',
  'workflow_action',
  'run_manual_step',
  'save_chip_draft',
  'save_deployment_draft',
  'publish_configuration',
  'export_report',
]);

export {definitions, workspaceDefinitions, proposalNames, inspectionNames};
