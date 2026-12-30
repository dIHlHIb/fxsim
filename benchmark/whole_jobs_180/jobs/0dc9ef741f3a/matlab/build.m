function mdl = build()
%BUILD  Construct the thermocouple channel-selector model and return its name.
%   Root inports : feeds (3x1, fixdt(1,13,4)), online (3x1, fixdt(1,7,1)),
%                  advance (1x1, fixdt(1,7,1)); period 0.03125 s.
%   Root outports: display (fixdt(1,13,4)), channel (fixdt(1,9,2)).
%   The selection logic is a MATLAB Function block with persistent state
%   (remembered channel, previous advance word).  Words are read as exact
%   scaled reals: feeds word = 16*value, flag/button word = 2*value.

Ts  = '0.03125';
mdl = 'kiln_tc_select';

if bdIsLoaded(mdl)
    bdclose(mdl);
end
new_system(mdl);

set_param(mdl, 'SolverType', 'Fixed-step', 'Solver', 'FixedStepDiscrete', ...
    'FixedStep', Ts);

% ---- root inports ----------------------------------------------------------
add_block('simulink/Sources/In1', [mdl '/feeds'], 'Position', [30 40 60 54]);
set_param([mdl '/feeds'], 'PortDimensions', '3', 'OutDataTypeStr', 'fixdt(1,13,4)', ...
    'SampleTime', Ts);
add_block('simulink/Sources/In1', [mdl '/online'], 'Position', [30 100 60 114]);
set_param([mdl '/online'], 'PortDimensions', '3', 'OutDataTypeStr', 'fixdt(1,7,1)', ...
    'SampleTime', Ts);
add_block('simulink/Sources/In1', [mdl '/advance'], 'Position', [30 160 60 174]);
set_param([mdl '/advance'], 'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(1,7,1)', ...
    'SampleTime', Ts);

% ---- selection logic --------------------------------------------------------
blk = [mdl '/Select'];
add_block('simulink/User-Defined Functions/MATLAB Function', blk, ...
    'Position', [150 60 280 170]);

rt = sfroot;
ch = rt.find('-isa', 'Stateflow.EMChart', 'Path', blk);

lines = {
'function [disp_out, chan_out] = select_channel(feeds, online, advance)'
'persistent remembered prev_word'
'if isempty(remembered)'
'    remembered = 1;'
'    prev_word = 0;'
'end'
'aw = 2 * double(advance);            % button word (0 or 1)'
'if aw == 1 && prev_word == 0'
'    start_pos = mod(remembered, 3) + 1;'
'else'
'    start_pos = remembered;'
'end'
'disp_out = 0;'
'chan_out = 0;'
'found = false;'
'for k = 0:2'
'    c = mod(start_pos - 1 + k, 3) + 1;'
'    v = double(feeds(c));            % voltage in mV, exact (word/16)'
'    if ~found && 2 * double(online(c)) == 1 && v <= 75'
'        found = true;'
'        disp_out = v;'
'        chan_out = c;'
'        remembered = c;'
'    end'
'end'
'prev_word = aw;'
'end'
};
ch.Script = strjoin(lines, newline);

% ---- data typing ------------------------------------------------------------
d = ch.find('-isa', 'Stateflow.Data', 'Name', 'feeds');
d.Scope = 'Input'; d.DataType = 'fixdt(1,13,4)'; d.Props.Array.Size = '3';
d = ch.find('-isa', 'Stateflow.Data', 'Name', 'online');
d.Scope = 'Input'; d.DataType = 'fixdt(1,7,1)'; d.Props.Array.Size = '3';
d = ch.find('-isa', 'Stateflow.Data', 'Name', 'advance');
d.Scope = 'Input'; d.DataType = 'fixdt(1,7,1)'; d.Props.Array.Size = '1';
d = ch.find('-isa', 'Stateflow.Data', 'Name', 'disp_out');
d.Scope = 'Output'; d.DataType = 'double'; d.Props.Array.Size = '1';
d = ch.find('-isa', 'Stateflow.Data', 'Name', 'chan_out');
d.Scope = 'Output'; d.DataType = 'double'; d.Props.Array.Size = '1';

% ---- root outports ----------------------------------------------------------
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToDisplayType'], ...
    'Position', [300 60 330 80]);
set_param([mdl '/ToDisplayType'], 'OutDataTypeStr', 'fixdt(1,13,4)');
add_block('simulink/Signal Attributes/Data Type Conversion', [mdl '/ToChannelType'], ...
    'Position', [300 120 330 140]);
set_param([mdl '/ToChannelType'], 'OutDataTypeStr', 'fixdt(1,9,2)');
add_block('simulink/Sinks/Out1', [mdl '/display'], 'Position', [380 60 410 74]);
set_param([mdl '/display'], 'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(1,13,4)');
add_block('simulink/Sinks/Out1', [mdl '/channel'], 'Position', [380 120 410 134]);
set_param([mdl '/channel'], 'PortDimensions', '1', 'OutDataTypeStr', 'fixdt(1,9,2)');

% ---- wiring -----------------------------------------------------------------
add_line(mdl, 'feeds/1', 'Select/1', 'autorouting', 'on');
add_line(mdl, 'online/1', 'Select/2', 'autorouting', 'on');
add_line(mdl, 'advance/1', 'Select/3', 'autorouting', 'on');
add_line(mdl, 'Select/1', 'ToDisplayType/1', 'autorouting', 'on');
add_line(mdl, 'Select/2', 'ToChannelType/1', 'autorouting', 'on');
add_line(mdl, 'ToDisplayType/1', 'display/1', 'autorouting', 'on');
add_line(mdl, 'ToChannelType/1', 'channel/1', 'autorouting', 'on');
end
