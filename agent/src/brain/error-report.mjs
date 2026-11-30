// User-facing text for terminal model errors. None of these branches changes
// experiment state, and the wording must never imply that they did; the
// controller remains the only party that reports executed work.

const DEFAULT = '模型连接或结构化输出暂不可用；实验状态未改变。';

const MESSAGES = {
  model_invalid_action: '模型返回的单次动作格式无效，修复后仍未完成；未执行这些无效动作，已保留此前实际查询记录；实验状态未改变。',
  model_invalid_structured_result: '模型最终回答格式未通过校验，已保留此前实际查询记录；实验状态未改变。',
  model_round_limit: '本次分析轮次已用尽，最终总结尚未完成；实验状态未改变。',
  model_tool_round_limit: '本次分析轮次已用尽，最终总结尚未完成；实验状态未改变。',
  model_total_timeout: '本次分析达到时间上限，最终总结尚未完成；实验状态未改变。',
  model_timeout: '本次分析达到时间上限，最终总结尚未完成；实验状态未改变。',
  model_configuration_changed: '模型配置或账户在分析中发生变化，本次分析已停止；实验状态未改变。',
  provider_output_limit_without_text: '模型达到本次输出上限，但没有返回回答正文；实验状态未改变。',
  provider_no_final_text: '模型没有返回最终回答正文；实验状态未改变。',
  provider_error_envelope: '模型服务返回了错误信息；实验状态未改变。',
  provider_empty_text: '模型服务本次返回空回答；实验状态未改变。',
};

export function failureMessage(code) {
  if (code.startsWith('model_finalization_')) {
    return '本次分析已到最后收尾阶段，但模型未返回符合约束的最终总结；已返回的工具记录保留，未追加查询或操作；实验状态未改变。';
  }
  return MESSAGES[code] ?? DEFAULT;
}
