"""Project the immutable workflow's configured ports without querying instruments."""
from .common import APIError


def station_routes(controller, workflow_id):
    with controller.store.connect() as rt:
        wf = controller.get(workflow_id, rt)
        result = {'workflowId': wf['id'], 'machine': wf.get('machine'),
                  'deploymentVersionId': wf.get('deploymentVersionId'), 'routes': {}}
        if wf.get('mode') != 'real':
            return result
        bound = controller.for_workflow(workflow_id, rt)
        try:
            bound._assert_adapter_binding(wf)
        except APIError as exc:
            if exc.code != 'ADAPTER_CHANGED':
                raise
            return result
        profile = bound.profile
        instrument = profile.get('instrument', {})
        resource_routes = profile.get('routingByResource')
        for resource in wf.get('resourceIds', []):
            if resource not in profile.get('resources', {}):
                continue
            route = resource_routes.get(resource, {}) if isinstance(resource_routes, dict) else instrument
            projected = {}
            for role, physical, logical in [('drive', 'xyPhysical', 'xy'), ('excite', 'readoutPhysical', 'readout'),
                                            ('receive', 'adcPhysical', 'adc')]:
                pair = route.get(physical, route.get(logical))
                if isinstance(pair, (list, tuple)) and len(pair) == 2 and all(type(x) is int and x >= 0 for x in pair):
                    projected[role] = {'pair': list(pair), 'physical': physical in route}
            bias = profile.get('biasRoutes', {}).get(resource, {})
            if type(bias.get('board')) is int and type(bias.get('channel')) is int:
                projected['bias'] = {'pair': [bias['board'], bias['channel']], 'physical': True}
            result['routes'][resource] = projected
        return result
