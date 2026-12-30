function mdl = build()
%BUILD Construct the tray dispatch model and return its name.
%   Discrete model, fixed step 0.5 s. Stored tray count starts at 4.
%   Each tick: total = stored + arrivals; packed = (total >= 11);
%   loose = total - 11*packed; stored <- loose.
%   No stimulus is included; the root Inport and Outports are driven externally.

mdl = 'tray_dispatch';
if bdIsLoaded(mdl)
    close_system(mdl, 0);
end
new_system(mdl);

set_param(mdl, 'SolverName', 'FixedStepDiscrete', 'FixedStep', '0.5');

T   = '0.5';
U5  = 'fixdt(0,5,0)';
U3  = 'fixdt(0,3,0)';

% Root Inport: arrivals
ain = [mdl '/arrivals'];
add_block('simulink/Sources/In1', ain, 'Port', '1', ...
          'OutDataTypeStr', U5, 'SampleTime', T);

% Stored tray count (state), initial 4 parts in the open tray
sto = [mdl '/stored'];
add_block('simulink/Discrete/Unit Delay', sto, ...
          'InitialCondition', '4', 'SampleTime', T);

% total = arrivals + stored
tot = [mdl '/total'];
add_block('simulink/Math Operations/Sum', tot, ...
          'Inputs', '++', 'AccumDataTypeStr', U5, 'OutDataTypeStr', U5);

% constant 11 (tray size)
c11 = [mdl '/tray_size'];
add_block('simulink/Sources/Constant', c11, ...
          'Value', '11', 'OutDataTypeStr', U5, 'SampleTime', T);

% full = (total >= 11)
ful = [mdl '/full'];
add_block('simulink/Logic and Bit Operations/Relational Operator', ful, ...
          'Operator', '>=');

% packed count as a 0/1 number in fixdt(0,3,0)
pck = [mdl '/packed_count'];
add_block('simulink/Signal Attributes/Data Type Conversion', pck, ...
          'OutDataTypeStr', U3, 'RndMeth', 'Floor', ...
          'SaturateOnIntegerOverflow', 'on');

% 11 * packed
ele = [mdl '/eleven_times'];
add_block('simulink/Math Operations/Gain', ele, ...
          'Gain', '11', 'OutDataTypeStr', U5, 'RndMeth', 'Floor');

% loose = total - 11*packed
los = [mdl '/loose'];
add_block('simulink/Math Operations/Sum', los, ...
          'Inputs', '+-', 'AccumDataTypeStr', U5, 'OutDataTypeStr', U5);

% Root Outports
outp = [mdl '/packed'];
add_block('simulink/Sinks/Out1', outp, 'Port', '1', 'SampleTime', T);
outl = [mdl '/loose_out'];
add_block('simulink/Sinks/Out1', outl, 'Port', '2', 'SampleTime', T);

% Wiring
add_line(mdl, 'arrivals/1', 'total/1', 'autorouting', 'on');
add_line(mdl, 'stored/1',   'total/2', 'autorouting', 'on');
add_line(mdl, 'total/1',    'full/1',  'autorouting', 'on');
add_line(mdl, 'tray_size/1','full/2',  'autorouting', 'on');
add_line(mdl, 'full/1',     'packed_count/1', 'autorouting', 'on');
add_line(mdl, 'packed_count/1', 'eleven_times/1', 'autorouting', 'on');
add_line(mdl, 'total/1',    'loose/1', 'autorouting', 'on');
add_line(mdl, 'eleven_times/1', 'loose/2', 'autorouting', 'on');
add_line(mdl, 'loose/1',    'stored/1', 'autorouting', 'on');
add_line(mdl, 'packed_count/1', 'packed/1', 'autorouting', 'on');
add_line(mdl, 'loose/1',    'loose_out/1', 'autorouting', 'on');

end
